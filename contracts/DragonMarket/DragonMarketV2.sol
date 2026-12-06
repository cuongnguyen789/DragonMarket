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

/// @title DragonMarketV2 — 1 cho CHUNG cho tat ca cac dot NFT Dragon (Wave 1 + Wave 2/3/4)
/// @notice Nguoi giu treo ban NFT, nguoi mua tra BNB. Phi cho 5% ve vi chu du an,
///         95% con lai ve nguoi ban. Ho tro nhieu hop dong NFT (mapping nft => tokenId => Listing),
///         nen NFT dot 3-4 (cung hop dong Wave 2) ban duoc luon, khong can market moi.
/// @notice List theo mau approve-roi-list: NFT van o vi nguoi ban cho den khi co
///         nguoi mua (khong chuyen NFT thang vao market). Thanh toan bang BNB.
/// @notice Khac DragonMarket V1: them chong seller tu mua listing cua minh (wash trade),
///         owner co the them hop dong NFT moi bang setNftAllowed.
contract DragonMarketV2 is Ownable, ReentrancyGuard {
    struct Listing {
        address seller;
        uint256 price;
        bool active;
    }

    uint256 public constant ROYALTY_BPS = 500; // 5% phi cho ve owner
    uint256 public constant LISTING_FEE = 0;
    uint256 public constant MIN_PRICE = 0.0001 ether;

    mapping(address => bool) public allowedNft;
    mapping(address => mapping(uint256 => Listing)) public listings;

    event NftAllowed(address indexed nft, bool allowed);
    event Listed(address indexed nft, address indexed seller, uint256 indexed tokenId, uint256 price);
    event Sold(address indexed nft, address indexed buyer, uint256 indexed tokenId, uint256 price, uint256 fee);
    event Cancelled(address indexed nft, address indexed seller, uint256 indexed tokenId);
    event PriceUpdated(address indexed nft, address indexed seller, uint256 indexed tokenId, uint256 newPrice);

    /// @param nftAddresses Cac hop dong NFT duoc ban (vd Wave 1 + Wave 2).
    /// @param initialOwner Vi chu du an - nhan phi cho + quyen admin.
    constructor(
        address[] memory nftAddresses,
        address initialOwner
    ) Ownable(initialOwner) {
        require(initialOwner != address(0), "Bad owner");
        for (uint256 i = 0; i < nftAddresses.length; i++) {
            require(nftAddresses[i] != address(0), "Bad NFT");
            allowedNft[nftAddresses[i]] = true;
            emit NftAllowed(nftAddresses[i], true);
        }
    }

    /// @notice Owner them/bot hop dong NFT duoc ban (cho dot sau neu co hop dong NFT moi).
    function setNftAllowed(address nftAddress, bool allowed) external onlyOwner {
        require(nftAddress != address(0), "Bad NFT");
        allowedNft[nftAddress] = allowed;
        emit NftAllowed(nftAddress, allowed);
    }

    modifier onlyAllowedNft(address nftAddress) {
        require(allowedNft[nftAddress], "NFT not allowed");
        _;
    }

    /// @notice Treo ban 1 NFT. Can approve market cho tokenId nay truoc.
    function list(address nftAddress, uint256 tokenId, uint256 price) external payable onlyAllowedNft(nftAddress) {
        require(msg.value == LISTING_FEE, "Wrong listing fee");
        require(price >= MIN_PRICE, "Price too low");
        require(!listings[nftAddress][tokenId].active, "Already listed");
        IERC721Market m = IERC721Market(nftAddress);
        require(m.ownerOf(tokenId) == msg.sender, "Not owner");
        require(
            m.getApproved(tokenId) == address(this) ||
                m.isApprovedForAll(msg.sender, address(this)),
            "Market not approved"
        );
        listings[nftAddress][tokenId] = Listing({seller: msg.sender, price: price, active: true});
        emit Listed(nftAddress, msg.sender, tokenId, price);
    }

    /// @notice Huy treo ban (chi nguoi ban).
    function cancel(address nftAddress, uint256 tokenId) external {
        Listing storage l = listings[nftAddress][tokenId];
        require(l.active, "Not listed");
        require(l.seller == msg.sender, "Not seller");
        l.active = false;
        emit Cancelled(nftAddress, msg.sender, tokenId);
    }

    /// @notice Doi gia treo (chi nguoi ban).
    function setPrice(address nftAddress, uint256 tokenId, uint256 newPrice) external {
        Listing storage l = listings[nftAddress][tokenId];
        require(l.active, "Not listed");
        require(l.seller == msg.sender, "Not seller");
        require(newPrice >= MIN_PRICE, "Price too low");
        l.price = newPrice;
        emit PriceUpdated(nftAddress, msg.sender, tokenId, newPrice);
    }

    /// @notice Mua NFT dang treo. Tra dung gia bang BNB.
    function buy(address nftAddress, uint256 tokenId) external payable nonReentrant onlyAllowedNft(nftAddress) {
        Listing storage l = listings[nftAddress][tokenId];
        require(l.active, "Not listed");
        require(msg.value == l.price, "Wrong value");
        address seller = l.seller;
        require(msg.sender != seller, "Cannot buy own");
        uint256 price = l.price;
        l.active = false;
        uint256 fee = (price * ROYALTY_BPS) / 10000;
        uint256 toSeller = price - fee;
        IERC721Market(nftAddress).safeTransferFrom(seller, msg.sender, tokenId);
        (bool okFee, ) = payable(owner()).call{value: fee}("");
        require(okFee, "Fee transfer failed");
        (bool okSeller, ) = payable(seller).call{value: toSeller}("");
        require(okSeller, "Seller transfer failed");
        emit Sold(nftAddress, msg.sender, tokenId, price, fee);
    }

    /// @notice Doc 1 listing: (seller, price, active).
    function getListing(
        address nftAddress,
        uint256 tokenId
    ) external view returns (address seller, uint256 price, bool active) {
        Listing storage l = listings[nftAddress][tokenId];
        return (l.seller, l.price, l.active);
    }
}
