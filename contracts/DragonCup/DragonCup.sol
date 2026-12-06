// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @title DragonCup — hợp đồng giải đấu Dragon Cup. (BSC)
/// @notice TÁCH BIỆT KHỎI HỢP ĐỒNG ARENA (lệnh user 01/12 00:56):
///  hợp đồng Arena chỉ lo trận đấu + cược DG; hợp đồng này chỉ lo tiền
///  giải đấu: thu phí vào, hoàn tiền, trả thưởng.
/// @notice LUỒNG TIỀN TÁCH RIÊNG (user 01/12 00:55):
///  - Phí vào 0,002 BNB/người đi qua hợp đồng này, KHÔNG qua Arena.
///  - DG cược 5.000/ván (nếu có) chạy qua hợp đồng Arena như trận thường.
///  - Trận Cup KHÔNG CƯỢC (user 01/12 00:52): người chơi chỉ đóng phí vào.
/// @notice ĐĂNG KÝ (chốt 30/11 18:19–18:26, SỬA 01/12 07:45 thành 2 ngày): mở 2 ngày, phí 0,002 BNB,
///  chỉ cần Binance Agent ID (KHÔNG cần NFT), 1 ví = 1 suất, tối đa 100.
/// @notice HỦY + HOÀN (chốt 30/11 18:06–18:08, NHẮC LẠI 01/12 ~08:37): trong 2 ngày không đủ 100
///  người thì giải tự hủy, hợp đồng tự hoàn 100% phí (0,002 BNB) cho từng
///  người đăng ký + 50.000 DG an ủi TỰ CLAIM (không đẩy).
/// @notice BNB PHÍ VÀO Ở YÊN TRONG HỢP ĐỒNG (chốt 01/12 01:14, user):
///  ví dự án A4 KHÔNG động chạm gì đến tiền giải đấu — KHÔNG rút phí vào.
///  0,2 BNB phí thu được ở yên trong hợp đồng để trả giải. Việc duy nhất
///  của A4 là: lúc trả thưởng, nếu tiền thưởng thiếu thì chuyển thêm phần
///  thiếu (BNB) + 30M DG vào để trả đủ cho người chơi.
/// @notice TRẢ THƯỞNG (chốt 30/11 18:38–18:41, SỬA 01/12 01:14): giải ghi
///  bằng đô, tổng 120 đô + 30.000.000 DG; lúc trả, phần đô đổi ra BNB theo
///  giá BNB lúc trả (owner tính ngoài chuỗi rồi ghi số BNB từng hạng vào lúc
///  chốt kết quả). KHÔNG nạp tiền thưởng trước: phí thu 0,2 BNB ở yên trong
///  hợp đồng; lúc trả thưởng A4 chỉ chuyển thêm phần thiếu (~0,017 BNB) +
///  30M DG vào. Người thắng TỰ CLAIM giải theo hạng của mình (không đẩy).
/// @notice BẢNG GIẢI DG (tổng đúng 30M, đã kiểm bằng python):
///  nhất 5M, nhì 3M, ba 2M, tư 1M, hạng 5–9 mỗi người 700K,
///  hạng 10–20 mỗi người 500K, hạng 21–50 mỗi người 300K,
///  hạng 51–100 mỗi người 20K.
/// @notice Hạn claim giải: 7 ngày sau khi chốt kết quả (đề xuất trong bản
///  thể lệ chi tiết). Quá hạn, phần chưa nhận owner được quét về.
import "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import "@openzeppelin/contracts/access/Ownable.sol";
import "@openzeppelin/contracts/utils/ReentrancyGuard.sol";

interface IAgentIdRegistry {
    function balanceOf(address owner) external view returns (uint256);
}

contract DragonCup is Ownable, ReentrancyGuard {
    IERC20 public immutable token; // $DG
    IAgentIdRegistry public immutable agentRegistry;

    uint256 public constant ENTRY_FEE = 0.002 ether;
    uint256 public constant MAX_PLAYERS = 100;
    uint256 public constant REGISTRATION_DURATION = 2 days;
    uint256 public constant CONSOLATION_DG = 50000 * 1e18;
    uint256 public constant TOTAL_PRIZE_DG = 30000000 * 1e18;
    uint256 public constant CLAIM_WINDOW = 7 days;

    uint256 public immutable registrationStart;
    uint256 public immutable registrationEnd;

    address[] public players;
    mapping(address => bool) public isRegistered;
    uint256 public playerCount;

    bool public cancelled;
    bool public resultsSet;
    uint256 public resultsSetAt;

    // Hạng của từng người (1 = nhất ... 100 = cuối). 0 = chưa có hạng.
    mapping(address => uint256) public rankOf;
    // Số BNB (wei) của từng hạng, owner ghi lúc chốt kết quả.
    mapping(address => uint256) public bnbPrizeOf;
    mapping(address => bool) public prizeClaimed;
    // Hoàn phí bị lỗi lúc đẩy tự động -> người đó tự rút lại.
    mapping(address => uint256) public pendingRefund;
    mapping(address => bool) public consolationClaimed;

    event Registered(address indexed player, uint256 indexed index);
    event RegistrationFull(uint256 totalPlayers);
    event Cancelled(uint256 players, uint256 refunded);
    event Refunded(address indexed player, uint256 amount, bool pushed);
    event ConsolationClaimed(address indexed player, uint256 amount);
    event ResultsFinalized(uint256 totalPlayers, uint256 totalBnbPrizes);
    event PrizeClaimed(address indexed player, uint256 rank, uint256 bnbAmount, uint256 dgAmount);
    event UnclaimedSwept(address indexed owner, uint256 bnbAmount, uint256 dgAmount);
    event FundsReceived(address indexed from, uint256 amount);

    constructor(
        address _owner,
        address _dgToken,
        address _agentRegistry,
        uint256 _registrationStart
    ) Ownable(_owner) {
        require(_dgToken != address(0), "dg zero");
        require(_agentRegistry != address(0), "registry zero");
        require(_registrationStart >= block.timestamp, "start in past");
        token = IERC20(_dgToken);
        agentRegistry = IAgentIdRegistry(_agentRegistry);
        registrationStart = _registrationStart;
        registrationEnd = _registrationStart + REGISTRATION_DURATION;
    }

    /// @notice Nhận BNB nạp thêm lúc trả thưởng (A4 chuyển phần thiếu vào).
    receive() external payable {
        emit FundsReceived(msg.sender, msg.value);
    }

    /// @notice DG thưởng của từng hạng (cố định, tổng 30M).
    function dgPrizeForRank(uint256 rank) public pure returns (uint256) {
        if (rank == 1) return 5000000 * 1e18;
        if (rank == 2) return 3000000 * 1e18;
        if (rank == 3) return 2000000 * 1e18;
        if (rank == 4) return 1000000 * 1e18;
        if (rank >= 5 && rank <= 9) return 700000 * 1e18;
        if (rank >= 10 && rank <= 20) return 500000 * 1e18;
        if (rank >= 21 && rank <= 50) return 300000 * 1e18;
        if (rank >= 51 && rank <= 100) return 20000 * 1e18;
        return 0;
    }

    function registrationOpen() public view returns (bool) {
        return
            !cancelled &&
            playerCount < MAX_PLAYERS &&
            block.timestamp >= registrationStart &&
            block.timestamp <= registrationEnd;
    }

    /// @notice Đăng ký: đúng 0,002 BNB, có Agent ID, 1 ví = 1 suất.
    ///  Đóng sai số tiền / đóng trùng / hết suất / hết hạn đều revert
    ///  (tiền không vào hợp đồng nên không cần hoàn).
    function register() external payable nonReentrant {
        require(registrationOpen(), "registration closed");
        require(msg.value == ENTRY_FEE, "fee must be 0.002 BNB");
        require(agentRegistry.balanceOf(msg.sender) > 0, "need Agent ID");
        require(!isRegistered[msg.sender], "already registered");

        isRegistered[msg.sender] = true;
        players.push(msg.sender);
        playerCount = players.length;
        emit Registered(msg.sender, playerCount);

        if (playerCount == MAX_PLAYERS) {
            emit RegistrationFull(playerCount);
        }
    }

    /// @notice Hủy giải khi hết hạn đăng ký (2 ngày) mà không đủ 100 người.
    ///  Ai cũng gọi được (không cần owner). Đẩy hoàn 0,002 BNB về từng
    ///  người đăng ký; ví nào nhận lỗi thì ghi lại để tự rút sau.
    function cancelTournament() external nonReentrant {
        require(!cancelled, "already cancelled");
        require(block.timestamp > registrationEnd, "registration not ended");
        require(playerCount < MAX_PLAYERS, "tournament is full");

        cancelled = true;
        uint256 refunded;
        for (uint256 i = 0; i < players.length; i++) {
            address player = players[i];
            (bool ok, ) = player.call{value: ENTRY_FEE}("");
            if (ok) {
                refunded++;
                emit Refunded(player, ENTRY_FEE, true);
            } else {
                pendingRefund[player] = ENTRY_FEE;
                emit Refunded(player, ENTRY_FEE, false);
            }
        }
        emit Cancelled(playerCount, refunded);
    }

    /// @notice Tự rút lại phí khi lần hoàn đẩy tự động bị lỗi.
    function claimRefund() external nonReentrant {
        require(cancelled, "not cancelled");
        uint256 amount = pendingRefund[msg.sender];
        require(amount > 0, "nothing to refund");
        pendingRefund[msg.sender] = 0;
        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "refund failed");
        emit Refunded(msg.sender, amount, false);
    }

    /// @notice Tự claim 50.000 DG an ủi khi giải bị hủy. DG do owner nạp
    ///  vào hợp đồng sau khi hủy (chuyển thẳng DG vào địa chỉ này).
    function claimConsolation() external nonReentrant {
        require(cancelled, "not cancelled");
        require(isRegistered[msg.sender], "not registered");
        require(!consolationClaimed[msg.sender], "already claimed");
        require(token.balanceOf(address(this)) >= CONSOLATION_DG, "consolation not funded");
        consolationClaimed[msg.sender] = true;
        require(token.transfer(msg.sender, CONSOLATION_DG), "dg transfer failed");
        emit ConsolationClaimed(msg.sender, CONSOLATION_DG);
    }

    /// @notice Chốt kết quả sau chung kết: owner ghi danh sách 100 người
    ///  theo thứ hạng + số BNB (wei) của từng hạng — phần đô đổi ra BNB
    ///  theo giá BNB lúc trả, owner tính ngoài chuỗi rồi ghi vào đây.
    function finalizeResults(
        address[] calldata ranked,
        uint256[] calldata bnbAmounts
    ) external onlyOwner {
        require(!cancelled, "cancelled");
        require(playerCount == MAX_PLAYERS, "not full yet");
        require(!resultsSet, "results already set");
        require(ranked.length == MAX_PLAYERS, "need 100 ranked");
        require(bnbAmounts.length == MAX_PLAYERS, "need 100 amounts");
        uint256 totalBnb;
        for (uint256 i = 0; i < MAX_PLAYERS; i++) {
            require(isRegistered[ranked[i]], "ranked not registered");
            require(rankOf[ranked[i]] == 0, "duplicate ranked");
            rankOf[ranked[i]] = i + 1;
            bnbPrizeOf[ranked[i]] = bnbAmounts[i];
            totalBnb += bnbAmounts[i];
        }
        resultsSet = true;
        resultsSetAt = block.timestamp;
        emit ResultsFinalized(MAX_PLAYERS, totalBnb);
    }

    /// @notice Người thắng tự claim giải theo hạng: BNB + DG cùng lúc.
    ///  Hạn claim 7 ngày sau khi chốt kết quả.
    function claimPrize() external nonReentrant {
        require(resultsSet, "results not set");
        uint256 rank = rankOf[msg.sender];
        require(rank > 0, "no rank");
        require(!prizeClaimed[msg.sender], "already claimed");
        require(block.timestamp <= resultsSetAt + CLAIM_WINDOW, "claim window closed");
        uint256 bnbAmount = bnbPrizeOf[msg.sender];
        uint256 dgAmount = dgPrizeForRank(rank);
        require(address(this).balance >= bnbAmount, "bnb prizes not funded");
        require(token.balanceOf(address(this)) >= dgAmount, "dg prizes not funded");
        prizeClaimed[msg.sender] = true;
        require(token.transfer(msg.sender, dgAmount), "dg transfer failed");
        (bool ok, ) = msg.sender.call{value: bnbAmount}("");
        require(ok, "bnb transfer failed");
        emit PrizeClaimed(msg.sender, rank, bnbAmount, dgAmount);
    }

    /// @notice Quét phần thưởng chưa ai nhận sau hạn claim 7 ngày về owner.
    function sweepUnclaimed() external onlyOwner nonReentrant {
        require(resultsSet, "results not set");
        require(block.timestamp > resultsSetAt + CLAIM_WINDOW, "claim window open");
        uint256 bnbAmount = address(this).balance;
        uint256 dgAmount = token.balanceOf(address(this));
        if (bnbAmount > 0) {
            (bool ok, ) = owner().call{value: bnbAmount}("");
            require(ok, "bnb sweep failed");
        }
        if (dgAmount > 0) {
            require(token.transfer(owner(), dgAmount), "dg sweep failed");
        }
        emit UnclaimedSwept(owner(), bnbAmount, dgAmount);
    }
}
