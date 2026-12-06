// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

import "@openzeppelin/contracts/token/ERC721/ERC721.sol";
import "@openzeppelin/contracts/access/Ownable.sol";
import "@openzeppelin/contracts/utils/Strings.sol";

/// @title BabyDragon — NFT rong con no ra tu trung DragonEgg
/// @notice Chi hop dong DragonEgg duoc mint (minter duy nhat, gan luc deploy).
///  Moi rong con co do hiem (tier 0=Common, 1=Rare, 2=Epic, 3=Legendary) va
///  4 chi so [power, attack, defense, speed] luu on-chain theo tokenId.
///  Giao dich khoa den 08/12/2026 00:00 UTC nhu trung (chi mint/burn truoc do).
///  tokenURI: baseURI + "baby/<tier>/<tokenId>.json" — file metadata theo bac,
///  noi dung gan anh rong da ve (collection egg-XXXX theo bac). File metadata
///  nay CHUA lam — can tao + host truoc khi mo ban (xem README).
contract BabyDragon is ERC721, Ownable {
    /// @notice GIẢ ĐỊNH chờ anh chốt giờ chính xác: mở giao dịch 08/12/2026 00:00 UTC.
    uint256 public constant TRANSFER_UNLOCK_TIME = 1796688000;

    /// @notice Hop dong trung duy nhat duoc mint rong con. Gan luc deploy, khong doi duoc.
    address public immutable eggContract;

    uint256 public totalMinted;

    mapping(uint256 => uint8) public tierOf;
    mapping(uint256 => uint256[4]) public statsOf;

    /// @notice Doc tron 4 chi so cua 1 rong con (getter cua mapping array chi tra tung phan tu).
    function getStats(uint256 tokenId) external view returns (uint256[4] memory) {
        return statsOf[tokenId];
    }

    string private _baseTokenURI;

    event BabyMinted(address indexed to, uint256 indexed tokenId, uint8 indexed tier);

    constructor(address eggContract_, string memory baseURI_) ERC721("BabyDragon", "BABY") Ownable(msg.sender) {
        require(eggContract_ != address(0), "Zero egg address");
        eggContract = eggContract_;
        _baseTokenURI = baseURI_;
    }

    /// @notice Chi DragonEgg goi duoc. Mint 1 rong con cho nguoi no trung.
    function mint(address to, uint8 tier, uint256[4] calldata stats) external returns (uint256) {
        require(msg.sender == eggContract, "Only egg contract");
        require(tier <= 3, "Bad tier");
        totalMinted += 1;
        uint256 tokenId = totalMinted;
        tierOf[tokenId] = tier;
        statsOf[tokenId] = stats;
        _safeMint(to, tokenId);
        emit BabyMinted(to, tokenId, tier);
        return tokenId;
    }

    /// @notice Chi owner duoc doi base URI (vd doi noi host metadata rong con).
    function setBaseURI(string calldata baseURI_) external onlyOwner {
        _baseTokenURI = baseURI_;
    }

    /// @notice Khoa giao dich den 08/12: truoc mo khoa, chi mint (from=0) va burn (to=0)
    ///  duoc phep. Sau mo khoa giao dich binh thuong.
    function _update(address to, uint256 tokenId, address auth) internal override returns (address) {
        address from = _ownerOf(tokenId);
        if (from != address(0) && to != address(0)) {
            require(block.timestamp >= TRANSFER_UNLOCK_TIME, "Transfers locked until 08 Dec 2026");
        }
        return super._update(to, tokenId, auth);
    }

    function tokenURI(uint256 tokenId) public view override returns (string memory) {
        _requireOwned(tokenId);
        return string.concat(_baseTokenURI, "baby/", _tierName(tierOf[tokenId]), "/", Strings.toString(tokenId), ".json");
    }

    function _tierName(uint8 tier) internal pure returns (string memory) {
        if (tier == 0) return "common";
        if (tier == 1) return "rare";
        if (tier == 2) return "epic";
        return "legendary";
    }

    function _baseURI() internal view override returns (string memory) {
        return _baseTokenURI;
    }
}
