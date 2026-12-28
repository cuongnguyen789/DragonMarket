// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "@openzeppelin/contracts/access/Ownable.sol";
import "@openzeppelin/contracts/utils/ReentrancyGuard.sol";

interface IERC721Market {
    function ownerOf(uint256 tokenId) external view returns (address);
    function getApproved(uint256 tokenId) external view returns (address);
    function isApprovedForAll(address owner, address operator) external view returns (bool);
    function safeTransferFrom(address from, address to, uint256 tokenId) external;
}

/// @title DragonMarket — cho NFT Dragon (BSC Chain 56)
/// @notice Nguoi giu treo ban NFT, nguoi mua tra BNB. Phi cho 5% ve vi chu du an,
///         95% con lai ve nguoi ban. Chi mo giao dich SAU KHI mint NFT ket thuc.
/// @notice List theo mau approve-roi-list: NFT van o vi nguoi ban cho den khi co
///         nguoi mua (khong chuyen NFT thang vao market). Thanh toan bang BNB.
contract DragonMarket is Ownable, ReentrancyGuard {
    struct Listing {
        address seller;
        uint256 price;
        bool active;
    }

    address public immutable nft;
    uint256 public constant ROYALTY_BPS = 500; // 5% phi cho ve owner
    uint256 public constant LISTING_FEE = 0;
    uint256 public constant MIN_PRICE = 0.0001 ether;
    uint256 public immutable UNLOCK_AT;

    mapping(uint256 => Listing) public listings;

    event Listed(address indexed seller, uint256 indexed tokenId, uint256 price);
    event Sold(address indexed buyer, uint256 indexed tokenId, uint256 price, uint256 fee);
    event Cancelled(address indexed seller, uint256 indexed tokenId);
    event PriceUpdated(address indexed seller, uint256 indexed tokenId, uint256 newPrice);

    /// @param nftAddress Hop dong NFT Dragon.
    /// @param unlockAt Thoi diem mo giao dich (thuong = luc mint NFT ket thuc).
    /// @param initialOwner Vi chu du an - nhan phi cho + quyen admin.
    constructor(
        address nftAddress,
        uint256 unlockAt,
        address initialOwner
    ) Ownable(initialOwner) {
        require(nftAddress != address(0), "Bad NFT");
        require(initialOwner != address(0), "Bad owner");
        nft = nftAddress;
        UNLOCK_AT = unlockAt;
    }

    function tradingOpen() public view returns (bool) {
        return block.timestamp >= UNLOCK_AT;
    }

    modifier onlyOpen() {
        require(tradingOpen(), "Trading not open");
        _;
    }

    /// @notice Treo ban 1 NFT. Can approve market cho tokenId nay truoc.
    function list(uint256 tokenId, uint256 price) external payable onlyOpen {
        require(msg.value == LISTING_FEE, "Wrong listing fee");
        require(price >= MIN_PRICE, "Price too low");
        require(!listings[tokenId].active, "Already listed");
        IERC721Market m = IERC721Market(nft);
        require(m.ownerOf(tokenId) == msg.sender, "Not owner");
        require(
            m.getApproved(tokenId) == address(this) ||
                m.isApprovedForAll(msg.sender, address(this)),
            "Market not approved"
        );
        listings[tokenId] = Listing({seller: msg.sender, price: price, active: true});
        emit Listed(msg.sender, tokenId, price);
    }

    /// @notice Huy treo ban (chi nguoi ban).
    function cancel(uint256 tokenId) external {
        Listing storage l = listings[tokenId];
        require(l.active, "Not listed");
        require(l.seller == msg.sender, "Not seller");
        l.active = false;
        emit Cancelled(msg.sender, tokenId);
    }

    /// @notice Doi gia treo (chi nguoi ban).
    function setPrice(uint256 tokenId, uint256 newPrice) external {
        Listing storage l = listings[tokenId];
        require(l.active, "Not listed");
        require(l.seller == msg.sender, "Not seller");
        require(newPrice >= MIN_PRICE, "Price too low");
        l.price = newPrice;
        emit PriceUpdated(msg.sender, tokenId, newPrice);
    }

    /// @notice Mua NFT dang treo. Tra dung gia bang BNB.
    function buy(uint256 tokenId) external payable nonReentrant onlyOpen {
        Listing storage l = listings[tokenId];
        require(l.active, "Not listed");
        require(msg.value == l.price, "Wrong value");
        address seller = l.seller;
        uint256 price = l.price;
        l.active = false;
        uint256 fee = (price * ROYALTY_BPS) / 10000;
        uint256 toSeller = price - fee;
        IERC721Market(nft).safeTransferFrom(seller, msg.sender, tokenId);
        (bool okFee, ) = payable(owner()).call{value: fee}("");
        require(okFee, "Fee transfer failed");
        (bool okSeller, ) = payable(seller).call{value: toSeller}("");
        require(okSeller, "Seller transfer failed");
        emit Sold(msg.sender, tokenId, price, fee);
    }

    /// @notice Doc 1 listing: (seller, price, active).
    function getListing(
        uint256 tokenId
    ) external view returns (address seller, uint256 price, bool active) {
        Listing storage l = listings[tokenId];
        return (l.seller, l.price, l.active);
    }
}
