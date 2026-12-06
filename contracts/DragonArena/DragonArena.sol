// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "@openzeppelin/contracts/access/Ownable.sol";
import "@openzeppelin/contracts/utils/Pausable.sol";
import "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import "@openzeppelin/contracts/token/ERC721/IERC721.sol";
import "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";
import "@openzeppelin/contracts/utils/cryptography/MessageHashUtils.sol";

interface IAgentIdRegistry {
    function balanceOf(address owner) external view returns (uint256);
}

/// @title Dragon Arena (BSC Chain 56)
/// @notice Đấu trường Dragon BSC: 1v1 / 2v2 / 3v3, cược $DG.
///         Trận đấu chạy OFF-CHAIN (server ghép trận, bốc rồng, chạy trận).
///         On-chain chỉ giữ tiền: nạp cược lúc vào phòng chờ, trả thưởng
///         lúc hết trận theo kết quả do server ký.
/// @notice Bốc rồng ngẫu nhiên: seed người chơi A + seed người chơi B +
///         seed server, hash keccak256 -> số rồng (0-283). Mỗi người chơi
///         commit seed lúc joinQueue (không đổi được sau đó).
/// @notice Chứng minh kết quả: server ký (chainId, arena, matchId, queueIds, winners,
///         isDraw). Hợp đồng chỉ trả tiền khi chữ ký đúng server.
///         Thắng: 95% pot cho người thắng (chia đều nếu đội thắng),
///         5% vào pool. Hòa: hoàn 100% cược cho cả 2 bên.
/// @notice Bỏ trận (mất mạng / quá 10s không đánh 2 lượt liên tiếp):
///         server ký kết quả đối thủ thắng, settle như bình thường.
/// @notice Giai đoạn mở cửa: 2 công tắc requireAgentId / requireNFT
///         do owner bật/tắt, không cần deploy lại.
///         Giai đoạn 1: cả 2 bật. Giai đoạn 2: tắt requireAgentId.
///         Giai đoạn 3: tắt cả 2.
contract DragonArena is Ownable, Pausable, ReentrancyGuard {
    using ECDSA for bytes32;

    IERC20 public immutable dgToken;
    IAgentIdRegistry public immutable agentRegistry;
    IERC721 public nftWave1;
    IERC721 public nftWave2;

    address public server;
    address public pool;

    bool public requireAgentId = true;
    bool public requireNFT = true;

    /// @notice 6 mức cược DG (18 decimals): 5k / 10k / 20k / 50k / 100k / 200k
    uint256[6] public wagerTiers = [
        5_000 ether,
        10_000 ether,
        20_000 ether,
        50_000 ether,
        100_000 ether,
        200_000 ether
    ];

    uint256 public constant WINNER_BPS = 9500; // 95% pot cho người thắng
    uint256 public constant POOL_BPS = 500; // 5% pot vào pool
    uint256 public constant CANCEL_TIMEOUT = 1 hours; // quá hạn này mới được hủy

    uint8 public constant STATUS_QUEUED = 0;
    uint8 public constant STATUS_SETTLED = 1;
    uint8 public constant STATUS_CANCELLED = 2;

    struct QueueEntry {
        address player;
        uint8 mode; // 1 = 1v1, 2 = 2v2, 3 = 3v3 (số người mỗi đội)
        uint256 wager;
        bytes32 seed; // seed người chơi commit lúc vào phòng chờ
        uint256 queuedAt;
        uint8 status;
    }

    uint256 public queueCounter;
    mapping(uint256 => QueueEntry) public queue;

    event PlayerQueued(
        uint256 indexed queueId,
        address indexed player,
        uint8 mode,
        uint256 wager,
        bytes32 seed
    );
    event MatchSettled(
        uint256 indexed matchId,
        address[] winners,
        uint256 prizeEach,
        uint256 poolFee,
        bool isDraw
    );
    event QueueCancelled(uint256 indexed queueId, address indexed player, uint256 wager);
    event ServerSet(address indexed newServer);
    event PoolSet(address indexed newPool);

    constructor(
        address _dgToken,
        address _agentRegistry,
        address _nftWave1,
        address _nftWave2,
        address _server,
        address _pool
    ) Ownable(msg.sender) {
        require(_dgToken != address(0), "dg zero");
        require(_agentRegistry != address(0), "registry zero");
        require(_server != address(0), "server zero");
        require(_pool != address(0), "pool zero");
        dgToken = IERC20(_dgToken);
        agentRegistry = IAgentIdRegistry(_agentRegistry);
        nftWave1 = IERC721(_nftWave1);
        nftWave2 = IERC721(_nftWave2);
        server = _server;
        pool = _pool;
    }

    /// @notice Vào phòng chờ: nạp cược DG vào hợp đồng.
    /// @param mode 1 = 1v1, 2 = 2v2, 3 = 3v3
    /// @param wager Phải là 1 trong 6 mức cược
    /// @param seed Số ngẫu nhiên người chơi tự tạo, commit để bốc rồng
    function joinQueue(uint8 mode, uint256 wager, bytes32 seed) external whenNotPaused nonReentrant returns (uint256 queueId) {
        require(mode >= 1 && mode <= 3, "mode 1-3");
        require(_isValidWager(wager), "wager tier");
        if (requireAgentId) {
            require(agentRegistry.balanceOf(msg.sender) > 0, "need Agent ID");
        }
        if (requireNFT) {
            require(
                nftWave1.balanceOf(msg.sender) > 0 || nftWave2.balanceOf(msg.sender) > 0,
                "need Dragon NFT"
            );
        }
        require(dgToken.transferFrom(msg.sender, address(this), wager), "dg transfer failed");

        queueId = ++queueCounter;
        queue[queueId] = QueueEntry({
            player: msg.sender,
            mode: mode,
            wager: wager,
            seed: seed,
            queuedAt: block.timestamp,
            status: STATUS_QUEUED
        });
        emit PlayerQueued(queueId, msg.sender, mode, wager, seed);
    }

    /// @notice Trả thưởng sau trận. Ai cũng gọi được (người thắng, server, bất kỳ ai).
    /// @param matchId Id trận do server gán (off-chain)
    /// @param queueIds Danh sách queueId của mọi người chơi trong trận
    /// @param winners Địa chỉ người thắng (đội thắng: đủ teamSize người).
    ///        Rỗng khi hòa.
    /// @param isDraw true = hòa, hoàn 100% cược cho mọi người chơi
    /// @param signature Server ký keccak256(abi.encode(block.chainid, address(this), matchId, queueIds, winners, isDraw))
    function settle(
        uint256 matchId,
        uint256[] calldata queueIds,
        address[] calldata winners,
        bool isDraw,
        bytes calldata signature
    ) external whenNotPaused nonReentrant {
        _verifyServerSig(matchId, queueIds, winners, isDraw, signature);
        (uint8 mode, uint256 wager, uint256 pot) = _lockMatch(queueIds);

        if (isDraw) {
            require(winners.length == 0, "draw has no winners");
            _refundAll(queueIds, wager);
            emit MatchSettled(matchId, winners, 0, 0, true);
            return;
        }

        _validateWinners(queueIds, winners, mode);
        uint256 prize = (pot * WINNER_BPS) / 10000;
        uint256 poolFee = pot - prize;
        uint256 prizeEach = prize / winners.length;

        for (uint256 i = 0; i < winners.length; i++) {
            require(dgToken.transfer(winners[i], prizeEach), "prize failed");
        }
        if (poolFee > 0) {
            require(dgToken.transfer(pool, poolFee), "pool fee failed");
        }
        emit MatchSettled(matchId, winners, prizeEach, poolFee, false);
    }

    /// @notice Hủy phòng chờ và lấy lại cược. Chỉ được hủy sau 1 giờ kể từ
    ///         lúc vào chờ (đề phòng server chết / không ghép được trận).
    function cancelQueue(uint256 queueId) external nonReentrant {
        QueueEntry storage e = queue[queueId];
        require(e.player == msg.sender, "not your queue");
        require(e.status == STATUS_QUEUED, "not queued");
        require(block.timestamp >= e.queuedAt + CANCEL_TIMEOUT, "wait 1h");
        e.status = STATUS_CANCELLED;
        require(dgToken.transfer(msg.sender, e.wager), "refund failed");
        emit QueueCancelled(queueId, msg.sender, e.wager);
    }

    // ---- Admin (owner) ----

    function setServer(address _server) external onlyOwner {
        require(_server != address(0), "server zero");
        server = _server;
        emit ServerSet(_server);
    }

    function setPool(address _pool) external onlyOwner {
        require(_pool != address(0), "pool zero");
        pool = _pool;
        emit PoolSet(_pool);
    }

    function setNFTs(address _nftWave1, address _nftWave2) external onlyOwner {
        nftWave1 = IERC721(_nftWave1);
        nftWave2 = IERC721(_nftWave2);
    }

    /// @notice Giai đoạn 1: cả 2 true. Giai đoạn 2: requireAgentId = false.
    ///         Giai đoạn 3: cả 2 false.
    function setRequireAgentId(bool v) external onlyOwner {
        requireAgentId = v;
    }

    function setRequireNFT(bool v) external onlyOwner {
        requireNFT = v;
    }

    function pause() external onlyOwner {
        _pause();
    }

    function unpause() external onlyOwner {
        _unpause();
    }

    /// @notice Cứu token lạ gửi nhầm vào hợp đồng. KHÔNG cứu được DG
    ///         (DG trong hợp đồng là tiền cược của người chơi, không phải token lạc).
    function rescue(address token, address to, uint256 amount) external onlyOwner {
        require(token != address(dgToken), "cannot rescue DG");
        require(to != address(0), "to zero");
        require(IERC20(token).transfer(to, amount), "rescue failed");
    }

    // ---- Internal ----

    function _verifyServerSig(
        uint256 matchId,
        uint256[] calldata queueIds,
        address[] calldata winners,
        bool isDraw,
        bytes calldata signature
    ) internal view {
        bytes32 digest =
            keccak256(abi.encode(block.chainid, address(this), matchId, queueIds, winners, isDraw));
        address signer = MessageHashUtils.toEthSignedMessageHash(digest).recover(signature);
        require(signer == server, "bad server sig");
    }

    /// @notice Khóa các queue entry của trận (chuyển sang SETTLED), trả về mode/wager/pot.
    function _lockMatch(uint256[] calldata queueIds)
        internal
        returns (uint8 mode, uint256 wager, uint256 pot)
    {
        uint256 n = queueIds.length;
        require(n == 2 || n == 4 || n == 6, "players 2/4/6");
        mode = uint8(n / 2);
        wager = queue[queueIds[0]].wager;
        for (uint256 i = 0; i < n; i++) {
            QueueEntry storage e = queue[queueIds[i]];
            require(e.status == STATUS_QUEUED, "not queued");
            require(e.mode == mode, "mode mismatch");
            require(e.wager == wager, "wager mismatch");
            e.status = STATUS_SETTLED;
            pot += wager;
        }
    }

    function _refundAll(uint256[] calldata queueIds, uint256 wager) internal {
        for (uint256 i = 0; i < queueIds.length; i++) {
            require(dgToken.transfer(queue[queueIds[i]].player, wager), "refund failed");
        }
    }

    /// @notice Người thắng phải nằm trong trận, không trùng nhau, đủ teamSize người.
    function _validateWinners(uint256[] calldata queueIds, address[] calldata winners, uint8 mode)
        internal
        view
    {
        require(winners.length == mode, "winners = teamSize");
        for (uint256 i = 0; i < winners.length; i++) {
            require(_isPlayer(queueIds, winners[i]), "winner not in match");
            for (uint256 j = i + 1; j < winners.length; j++) {
                require(winners[i] != winners[j], "dup winner");
            }
        }
    }

    // ---- View ----

    function _isValidWager(uint256 wager) internal view returns (bool) {
        for (uint256 i = 0; i < wagerTiers.length; i++) {
            if (wagerTiers[i] == wager) return true;
        }
        return false;
    }

    function _isPlayer(uint256[] calldata queueIds, address a) internal view returns (bool) {
        for (uint256 i = 0; i < queueIds.length; i++) {
            if (queue[queueIds[i]].player == a) return true;
        }
        return false;
    }
}
