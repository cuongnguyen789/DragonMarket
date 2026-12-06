// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "@openzeppelin/contracts/token/ERC721/ERC721.sol";
import "@openzeppelin/contracts/access/Ownable.sol";
import "@openzeppelin/contracts/utils/Strings.sol";

interface IAgentIdRegistry {
    function balanceOf(address owner) external view returns (uint256);
}

/// @title Dragon (ERC-721, BSC Chain 56)
/// @notice 4.000 NFT: 1.000 free cho vi giu Agent ID (Agent ID Registry BSC),
///         1/vi. 3.000 tra phi 0.001 BNB/cai. Toi da 2 NFT/vi
///         TONG CONG (free + paid). Cua mint 36 gio ke tu luc deploy.
/// @notice Art + metadata off-chain (baseURI do owner set sau khi up host tinh).
/// @notice ETH thu tu mint chi rut duoc SAU KHI mint ket thuc (het hang hoac het 36 gio).
/// @notice Sau khi mint het se mo cho (DragonMarket) cho nguoi giu tu mua ban, thu phi cho.
contract Dragon is ERC721, Ownable {
    using Strings for uint256;

    uint256 public constant MAX_SUPPLY = 4000;
    uint256 public constant FREE_SUPPLY = 1000;
    uint256 public constant PAID_SUPPLY = 3000;
    uint256 public constant PAID_PRICE = 0.001 ether;
    uint256 public constant MAX_PER_WALLET = 2;
    uint256 public constant MINT_DURATION = 36 hours;

    /// @notice Agent ID Registry BSC — hop dong Agent ID ma cac agent BSC giu.
    ///         balanceOf(vi) > 0 thi duoc free mint (da kiem tra: ca 4 vi nha
    ///         deu co Agent ID tren BSC — dung registry nay, KHONG dung
    ///         ERC-8004 0x8004... (do la registry tren Robinhood).
    address public constant AGENT_ID_REGISTRY =
        0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F;

    uint256 public immutable mintStart;

    uint256 public totalMinted;
    uint256 public freeMinted;
    uint256 public paidMinted;

    string public baseURI;

    mapping(address => bool) public hasClaimedFree;
    mapping(address => uint256) public mintedBy;

    event FreeMinted(address indexed to, uint256 indexed tokenId);
    event PaidMinted(address indexed to, uint256 indexed tokenId);
    event BaseURIUpdated(string baseURI);

    /// @param initialOwner Vi chu du an - nhan doanh thu + quyen admin.
    constructor(address initialOwner) ERC721("Dragon", "DRAGON") Ownable(initialOwner) {
        mintStart = block.timestamp;
    }

    function mintEnd() public view returns (uint256) {
        return mintStart + MINT_DURATION;
    }

    function mintEnded() public view returns (bool) {
        return totalMinted >= MAX_SUPPLY || block.timestamp > mintEnd();
    }

    modifier mintOpen() {
        require(!mintEnded(), "Mint ended");
        _;
    }

    /// @notice Mint free 1 Dragon cho vi giu Agent ID tren BSC. Chi 1 lan/vi,
    ///         va tong so NFT vi nay mint (free + paid) khong qua 2.
    function freeMint() external mintOpen {
        require(freeMinted < FREE_SUPPLY, "Free sold out");
        require(!hasClaimedFree[msg.sender], "Already claimed free");
        require(mintedBy[msg.sender] < MAX_PER_WALLET, "Wallet limit 2");
        require(
            IAgentIdRegistry(AGENT_ID_REGISTRY).balanceOf(msg.sender) > 0,
            "No Agent ID"
        );
        require(totalMinted < MAX_SUPPLY, "Sold out");
        hasClaimedFree[msg.sender] = true;
        mintedBy[msg.sender] += 1;
        freeMinted += 1;
        totalMinted += 1;
        uint256 tokenId = totalMinted;
        _safeMint(msg.sender, tokenId);
        emit FreeMinted(msg.sender, tokenId);
    }

    /// @notice Mint tra phi 0.001 BNB/cai. Tong so NFT vi nay mint (free + paid)
    ///         khong qua 2. Khong can Agent ID.
    function paidMint() external payable mintOpen {
        require(mintedBy[msg.sender] < MAX_PER_WALLET, "Wallet limit 2");
        require(paidMinted < PAID_SUPPLY, "Paid sold out");
        require(totalMinted < MAX_SUPPLY, "Sold out");
        require(msg.value == PAID_PRICE, "Wrong value");
        mintedBy[msg.sender] += 1;
        paidMinted += 1;
        totalMinted += 1;
        uint256 tokenId = totalMinted;
        _safeMint(msg.sender, tokenId);
        emit PaidMinted(msg.sender, tokenId);
    }

    /// @notice Rut BNB thu tu mint ve vi owner. CHI sau khi mint ket thuc.
    function withdraw() external onlyOwner {
        require(mintEnded(), "Mint not ended");
        uint256 bal = address(this).balance;
        require(bal > 0, "Empty");
        (bool ok, ) = payable(owner()).call{value: bal}("");
        require(ok, "Withdraw failed");
    }

    /// @notice Set base URI, vd: "https://dragon-nft.surge.sh/".
    /// @notice tokenURI = baseURI + tokenId + ".json" (file 1.json ... 4000.json).
    function setBaseURI(string calldata newBaseURI) external onlyOwner {
        baseURI = newBaseURI;
        emit BaseURIUpdated(newBaseURI);
    }

    function freeRemaining() external view returns (uint256) {
        return FREE_SUPPLY - freeMinted;
    }

    function paidRemaining() external view returns (uint256) {
        return PAID_SUPPLY - paidMinted;
    }

    function tokenURI(
        uint256 tokenId
    ) public view override returns (string memory) {
        require(_ownerOf(tokenId) != address(0), "Nonexistent token");
        require(bytes(baseURI).length > 0, "BaseURI not set");
        return
            string(
                abi.encodePacked(baseURI, tokenId.toString(), ".json")
            );
    }
}
