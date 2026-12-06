// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @title DragonClaimWave2 — claim 80.000 $DG cho mỗi NFT Dragon đợt 2–4. (BSC)
/// @notice CLAIM MỞ NGAY KHI DEPLOY (lệnh user 27/11 10:18): ai mint xong NFT
///  đợt 2 là bấm claim 80.000 DG được luôn — KHÔNG chờ mint kết thúc, KHÔNG
///  có thời gian chờ sau khi mint. Khác đợt 1 (claim chỉ mở khi mint đóng).
///  Chỉ giữ HẠN CUỐI: 17/05/2027 07:58 +07 (giống đợt 1).
/// @notice KHÓA CLAIM THEO TỪNG TOKENID (bài học PUNNY): claimed lưu theo
///  tokenId, KHÔNG theo địa chỉ ví — chuyển NFT sang ví mới cũng không
///  claim lại được. Chỉ chủ sở hữu hiện tại của NFT mới claim được nó.
/// @notice Phi claim 0,00001 BNB/lần claim (1 NFT/lần), về ví chủ dự án.
///  Nap token bằng cách chuyển thẳng DG vào contract này (không cần
///  approve/fund()). A4 nạp 239,6M DG (2.995 NFT x 80.000).
/// @notice Tổng claim tối đa: 2.995 NFT x 80.000 = 239.600.000 DG.
import "@openzeppelin/contracts/token/ERC20/IERC20.sol";

interface IDragonWave2 {
    function ownerOf(uint256 tokenId) external view returns (address);
}

contract DragonClaimWave2 {
    IERC20 public immutable token;
    IDragonWave2 public immutable nft;
    address public immutable owner;

    uint256 public constant AMOUNT_PER_NFT = 80000 * 1e18;
    uint256 public constant CLAIM_FEE = 0.00001 ether;
    /// @notice Hạn claim cuối: 17/05/2027 07:58 +07 (giống đợt 1).
    uint256 public constant CLAIM_DEADLINE = 1810515480;
    uint256 public constant MIN_TOKEN_ID = 1006;
    uint256 public constant MAX_TOKEN_ID = 4000;
    uint256 public constant MAX_SUPPLY = 2995;
    uint256 public constant MAX_CLAIMABLE = 2995 * 80000 * 1e18; // 239.600.000 DG

    /// @notice tokenId đã claim chưa — khóa theo từng NFT, không theo ví.
    mapping(uint256 => bool) public claimed;

    event Claimed(address indexed user, uint256 indexed tokenId, uint256 amount, uint256 fee);
    event Withdrawn(address indexed owner, uint256 amount);

    constructor(address _token, address _nft, address _owner) {
        require(_token != address(0) && _nft != address(0) && _owner != address(0), "Zero address");
        token = IERC20(_token);
        nft = IDragonWave2(_nft);
        owner = _owner;
    }

    /// @notice tokenId này đã claim chưa.
    function hasClaimed(uint256 tokenId) public view returns (bool) {
        return claimed[tokenId];
    }

    /// @notice Số DG tokenId này còn được claim (80.000 nếu đủ điều kiện, 0 nếu không).
    ///  Không phụ thuộc người gọi — chỉ kiểm tra NFT có tồn tại, chưa claim,
    ///  và còn trong hạn hay không. Claim mở ngay từ lúc deploy, không chờ gì.
    function claimable(uint256 tokenId) public view returns (uint256) {
        if (tokenId < MIN_TOKEN_ID || tokenId > MAX_TOKEN_ID) return 0;
        if (claimed[tokenId]) return 0;
        if (block.timestamp > CLAIM_DEADLINE) return 0;
        try nft.ownerOf(tokenId) returns (address) {
            return AMOUNT_PER_NFT;
        } catch {
            return 0; // NFT chưa mint
        }
    }

    /// @notice Claim 80.000 DG cho 1 NFT đợt 2–4 mà người gọi đang giữ.
    ///  Phi claim 0,00001 BNB/lần, chuyển thẳng về ví chủ dự án.
    ///  Mở ngay từ lúc deploy — mint xong NFT là claim được luôn, chỉ cần
    ///  còn trong hạn 17/05/2027.
    function claim(uint256 tokenId) external payable {
        require(tokenId >= MIN_TOKEN_ID && tokenId <= MAX_TOKEN_ID, "Invalid tokenId");
        require(msg.value == CLAIM_FEE, "Wrong claim fee");
        require(block.timestamp <= CLAIM_DEADLINE, "Claim closed");
        require(!claimed[tokenId], "Already claimed");
        require(nft.ownerOf(tokenId) == msg.sender, "Not NFT owner");
        claimed[tokenId] = true;
        (bool okFee, ) = payable(owner).call{value: CLAIM_FEE}("");
        require(okFee, "Fee transfer failed");
        require(token.transfer(msg.sender, AMOUNT_PER_NFT), "Transfer failed");
        emit Claimed(msg.sender, tokenId, AMOUNT_PER_NFT, CLAIM_FEE);
    }

    /// @notice Sau hạn claim, chủ dự án được rút số DG còn thừa về ví chủ.
    function withdrawUnclaimed(uint256 amount) external {
        require(msg.sender == owner, "Not owner");
        require(block.timestamp > CLAIM_DEADLINE, "Claim still open");
        require(token.transfer(owner, amount), "Withdraw failed");
        emit Withdrawn(owner, amount);
    }
}
