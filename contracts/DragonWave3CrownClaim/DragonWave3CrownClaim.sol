// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "@openzeppelin/contracts/access/Ownable.sol";
import "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import "@openzeppelin/contracts/token/ERC721/IERC721.sol";

interface IAgentIdRegistryClaim {
    function balanceOf(address owner) external view returns (uint256);
}

/// @title Dragon Wave 3 — Claim CROWN (BSC Chain 56) — NHÁP, chưa deploy
/// @notice Điều khoản anh chốt tối 19/12/2026:
///         - 1 NFT Wave 3 claim 10.000 CROWN, mỗi mã NFT claim đúng 1 lần.
///         - Phí claim 0,00001 BNB/lần, chuyển ngay về ví deploy đuôi 13.
///         - Claim hết hạn 00:00 ngày 30/12/2026 giờ Việt Nam
///           (17:00 UTC 29/12/2026); tới đúng mốc đó là đóng claim.
///         - Token CROWN claim xong CHỈ CHUYỂN ĐƯỢC, KHÔNG BÁN ĐƯỢC kể cả
///           khi đã có pool thanh khoản CROWN/BNB. Chỉ mở giao dịch cho
///           token claim vào ngày 01/01/2027.
///         - KHÔNG có pause/unpause claim, KHÔNG gia hạn, KHÔNG kéo dài:
///           claim đóng đúng 00:00 30/12/2026 giờ Việt Nam.
///         - Token không ai claim còn thừa trong hợp đồng: chủ hợp đồng
///           được rút số thừa khi đóng claim (sau hạn 30/12/2026).
/// @notice CÁCH KHÓA BÁN — LƯU Ý QUAN TRỌNG: token CROWN đã deploy
///         (0xd28A63E0e3c8CCFFf76Fcc74fC074933fa35929B) là ERC20 thường,
///         không pause/blacklist, nên KHÔNG chặn bán được trên chính
///         token đó. Hợp đồng này giữ CROWN claim trong két (escrow):
///         claim xong ghi số dư khóa lockedBalance[ví], chuyển số dư
///         khóa cho ví khác được ngay bằng transferLocked(), nhưng rút
///         CROWN thật ra ví (withdrawLocked) chỉ mở từ 01/01/2027 —
///         trước mốc đó không có CROWN thật trong tay để bán vào pool.
///         Sau 01/01/2027 rút ra là CROWN thường, bán/chuyển tự do.
/// @notice Nạp quỹ: chuyển CROWN thẳng vào hợp đồng này trước khi mở
///         claim (tối đa cần 500 x 10.000 = 5.000.000 CROWN). Claim chỉ
///         chạy khi số dư CROWN đủ trả phần khóa mới, không hứa khống.
/// @notice Chủ hợp đồng rút thừa: withdrawUnclaimed() sau khi đóng claim
///         chỉ rút được phần vượt trên tổng số dư khóa chưa rút
///         (totalLocked) — không đụng được CROWN người ta đã claim.
/// @notice Cổng chỉ agent: claim phải giữ Agent ID và đang sở hữu NFT
///         Wave 3 đó. Chuyển số dư khóa và rút sau 01/01/2027 không
///         kiểm Agent ID (token đã claim là tài sản của người giữ).
contract DragonWave3CrownClaim is Ownable, ReentrancyGuard {
    uint256 public constant CLAIM_AMOUNT = 10_000 ether; // 10.000 CROWN, 18 decimals
    uint256 public constant CLAIM_FEE = 0.00001 ether;
    /// @notice 00:00 30/12/2026 giờ Việt Nam = 17:00 UTC 29/12/2026.
    uint256 public constant CLAIM_DEADLINE = 1798563600;
    /// @notice 00:00 01/01/2027 giờ Việt Nam = 17:00 UTC 31/12/2026.
    ///         Từ mốc này rút CROWN thật ra ví được (mở giao dịch).
    uint256 public constant TRADING_OPEN = 1798736400;

    /// @notice Token CROWN (truyền lúc deploy):
    ///         0xd28A63E0e3c8CCFFf76Fcc74fC074933fa35929B
    address public immutable CROWN;
    /// @notice Hợp đồng NFT Dragon Wave 3 (truyền lúc deploy).
    address public immutable WAVE3;
    /// @notice Agent ID Registry BSC (truyền lúc deploy):
    ///         0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F
    address public immutable AGENT_ID_REGISTRY;
    /// @notice Ví deploy đuôi 13 nhận phí claim (truyền lúc deploy):
    ///         0xdE0b742753E3A2bfE7a7D2F247eF1ab2515dae13
    address public immutable FEE_RECIPIENT;

    uint256 public totalLocked;
    uint256 public totalClaimedCount;

    mapping(uint256 => bool) public claimed;
    mapping(address => uint256) public lockedBalance;

    event Claimed(address indexed wallet, uint256 indexed tokenId, uint256 amount);
    event LockedTransferred(address indexed from, address indexed to, uint256 amount);
    event LockedWithdrawn(address indexed wallet, uint256 amount);
    event UnclaimedWithdrawn(address indexed owner, uint256 amount);

    /// @param initialOwner Ví deploy đuôi 13 — owner ban đầu.
    /// @param crown Token CROWN.
    /// @param wave3 Hợp đồng NFT Dragon Wave 3.
    /// @param agentIdRegistry Sổ đăng ký Agent ID BSC.
    /// @param feeRecipient Ví deploy đuôi 13 nhận phí claim.
    constructor(
        address initialOwner,
        address crown,
        address wave3,
        address agentIdRegistry,
        address feeRecipient
    ) Ownable(initialOwner) {
        require(crown != address(0), "CROWN zero");
        require(wave3 != address(0), "Wave3 zero");
        require(agentIdRegistry != address(0), "Registry zero");
        require(feeRecipient != address(0), "Fee recipient zero");
        CROWN = crown;
        WAVE3 = wave3;
        AGENT_ID_REGISTRY = agentIdRegistry;
        FEE_RECIPIENT = feeRecipient;
    }

    /// @notice Mã NFT này còn claim được không (chưa claim + trước hạn).
    function claimable(uint256 tokenId) public view returns (bool) {
        return !claimed[tokenId] && block.timestamp < CLAIM_DEADLINE;
    }

    /// @notice CROWN thừa chủ hợp đồng rút được sau khi đóng claim
    ///         (số dư hợp đồng trừ tổng số dư khóa chưa rút).
    function unclaimedAmount() public view returns (uint256) {
        uint256 bal = IERC20(CROWN).balanceOf(address(this));
        return bal > totalLocked ? bal - totalLocked : 0;
    }

    /// @notice Claim 10.000 CROWN cho 1 NFT Wave 3 đang sở hữu.
    ///         Phí 0,00001 BNB chuyển ngay về ví deploy đuôi 13.
    ///         CROWN ghi vào số dư khóa: chuyển được, chưa bán/rút được
    ///         tới 01/01/2027.
    function claim(uint256 tokenId) external payable nonReentrant {
        require(block.timestamp < CLAIM_DEADLINE, "Claim closed");
        require(
            IAgentIdRegistryClaim(AGENT_ID_REGISTRY).balanceOf(msg.sender) > 0,
            "No Agent ID"
        );
        require(!claimed[tokenId], "Already claimed");
        require(
            IERC721(WAVE3).ownerOf(tokenId) == msg.sender,
            "Not NFT owner"
        );
        require(msg.value == CLAIM_FEE, "Wrong fee");
        require(
            IERC20(CROWN).balanceOf(address(this)) >=
                totalLocked + CLAIM_AMOUNT,
            "Claim fund insufficient"
        );
        claimed[tokenId] = true;
        lockedBalance[msg.sender] += CLAIM_AMOUNT;
        totalLocked += CLAIM_AMOUNT;
        totalClaimedCount += 1;
        (bool ok, ) = FEE_RECIPIENT.call{value: CLAIM_FEE}("");
        require(ok, "Fee transfer failed");
        emit Claimed(msg.sender, tokenId, CLAIM_AMOUNT);
    }

    /// @notice Chuyển số dư CROWN khóa cho ví khác — được chuyển ngay cả
    ///         trước 01/01/2027, nhưng người nhận cũng chỉ rút/bán được
    ///         từ 01/01/2027.
    function transferLocked(address to, uint256 amount) external nonReentrant {
        require(to != address(0), "To zero");
        require(to != msg.sender, "To self");
        require(amount > 0, "Amount zero");
        require(lockedBalance[msg.sender] >= amount, "Insufficient locked");
        lockedBalance[msg.sender] -= amount;
        lockedBalance[to] += amount;
        emit LockedTransferred(msg.sender, to, amount);
    }

    /// @notice Rút CROWN thật ra ví — chỉ từ 01/01/2027 (mở giao dịch
    ///         cho token claim). Trước mốc đó revert, không bán được.
    function withdrawLocked(uint256 amount) external nonReentrant {
        require(block.timestamp >= TRADING_OPEN, "Trading not open");
        require(amount > 0, "Amount zero");
        require(lockedBalance[msg.sender] >= amount, "Insufficient locked");
        lockedBalance[msg.sender] -= amount;
        totalLocked -= amount;
        require(IERC20(CROWN).transfer(msg.sender, amount), "CROWN transfer failed");
        emit LockedWithdrawn(msg.sender, amount);
    }

    /// @notice Chủ hợp đồng rút CROWN thừa không ai claim, chỉ khi đã
    ///         đóng claim (sau hạn). Không đụng được số dư khóa đã claim.
    function withdrawUnclaimed() external onlyOwner nonReentrant {
        require(block.timestamp >= CLAIM_DEADLINE, "Claim not closed");
        uint256 amount = unclaimedAmount();
        require(amount > 0, "Nothing unclaimed");
        require(IERC20(CROWN).transfer(owner(), amount), "CROWN transfer failed");
        emit UnclaimedWithdrawn(owner(), amount);
    }

}
