// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "@openzeppelin/contracts/token/ERC721/ERC721.sol";
import "@openzeppelin/contracts/access/Ownable.sol";
import "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import "@openzeppelin/contracts/utils/Strings.sol";
import "@openzeppelin/contracts/token/ERC20/IERC20.sol";

interface IAgentIdRegistryW3 {
    function balanceOf(address owner) external view returns (uint256);
}

interface IWBNBW3 is IERC20 {
    function deposit() external payable;
}

interface IUniswapV2PairW3 {
    function sync() external;
}

/// @title Dragon Wave 3 (ERC-721, BSC Chain 56) — NHÁP, chưa deploy
/// @notice Hợp đồng RIÊNG cho đợt 3 (tách riêng như đợt 1 và đợt 2),
///         không dùng lại hợp đồng Wave 2.
/// @notice Điều khoản anh chốt tối 19/12/2026:
///         - Chỉ ví giữ Agent ID mới mint được (free và paid), ví thường revert.
///         - Mở 09:00 sáng 20/12/2026 giờ Việt Nam (02:00 UTC),
///           đóng 09:00 sáng 27/12/2026 giờ Việt Nam (02:00 UTC), mở 7 ngày.
///         - Tổng 500 NFT: free 100 (mỗi ví 1 free), paid 400 giá
///           0,002 BNB/cái, tối đa 3 paid/ví, tổng tối đa 4 NFT/ví.
///         - Tất cả ví agent đều được mint, kể cả ví đã mint free đợt 1/2
///           (không kiểm tra lịch sử đợt 1/2 như hợp đồng Wave 2).
///         - Mã NFT tiếp nối bộ cũ: bắt đầu 1916 (Wave 2 đã mint 910,
///           mã cuối 1915), kết thúc 2415. Ảnh/metadata bộ cũ, baseURI cũ.
///         - Ví deploy đuôi 13 (0xdE0b...dae13) là owner ban đầu.
///         - KHÔNG có pause/unpause mint (anh lệnh: không cần mở dừng lại).
///         - Tiền bán paid mint 100% vào pool thanh khoản CROWN/BNB:
///           hợp đồng giữ BNB, seedPool() wrap thành WBNB + chuyển kèm
///           toàn bộ CROWN hợp đồng đang giữ (nếu owner nạp vào để ghép
///           tỉ lệ) thẳng vào pair rồi sync(). Không mint LP token nên
///           không có LP để cướp — thanh khoản nằm vĩnh viễn trong pair
///           (cơ chế donate + sync như Wave 2). Owner KHÔNG có hàm rút
///           BNB bán NFT ra ngoài pool.
///         - Pool CROWN/BNB anh tự thêm sau, nên địa chỉ pair chưa có lúc
///           deploy: owner setCrownBnbPair() khi pair đã tạo, trước khi
///           seedPool(). seedPool() chỉ owner gọi được sau khi mint đóng
///           (hết 7 ngày hoặc bán hết 500) để không ai seed giữa đợt bán.
/// @notice KHÔNG gia hạn, KHÔNG kéo dài: đóng mint đúng sau 7 ngày.
///         Owner chỉ còn setBaseURI và setCrownBnbPair. Owner không đổi
///         được giá, hạn mức free/paid, giới hạn mỗi ví, giờ mở, giờ đóng.
contract DragonWave3 is ERC721, Ownable, ReentrancyGuard {
    using Strings for uint256;

    uint256 public constant TOKEN_ID_START = 1916;
    uint256 public constant MAX_SUPPLY = 500;
    uint256 public constant FREE_SUPPLY = 100;
    uint256 public constant PAID_SUPPLY = 400;
    uint256 public constant PAID_PRICE = 0.002 ether;
    uint256 public constant MAX_FREE_PER_WALLET = 1;
    uint256 public constant MAX_PAID_PER_WALLET = 3;

    /// @notice 09:00 20/12/2026 giờ Việt Nam = 02:00 UTC.
    uint256 public constant MINT_OPEN = 1797732000;
    /// @notice 09:00 27/12/2026 giờ Việt Nam = 02:00 UTC (mở 7 ngày).
    uint256 public constant MINT_CLOSE = 1798336800;

    /// @notice Agent ID Registry BSC (truyền lúc deploy, kiểm lại sau deploy):
    ///         0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F
    address public immutable AGENT_ID_REGISTRY;
    /// @notice Token CROWN (truyền lúc deploy):
    ///         0xd28A63E0e3c8CCFFf76Fcc74fC074933fa35929B
    address public immutable CROWN;
    /// @notice WBNB BSC (truyền lúc deploy):
    ///         0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c
    address public immutable WBNB;

    uint256 public totalMinted;
    uint256 public freeMinted;
    uint256 public paidMinted;
    string public baseURI;

    /// @notice Pair CROWN/BNB (PancakeSwap V2), owner set khi anh đã tự
    ///         tạo/thêm pool. Chưa set thì seedPool() revert, BNB nằm yên
    ///         trong hợp đồng, không đi đâu được.
    address public crownBnbPair;

    mapping(address => uint256) public freeMintedBy;
    mapping(address => uint256) public paidMintedBy;

    event Minted(address indexed to, uint256 indexed tokenId, bool free);
    event BaseURIUpdated(string baseURI);
    event CrownBnbPairSet(address indexed pair);
    event PoolSeeded(uint256 crownAmount, uint256 bnbAmount, uint256 timestamp);

    /// @param initialOwner Ví deploy đuôi 13 — owner ban đầu.
    /// @param agentIdRegistry Sổ đăng ký Agent ID BSC.
    /// @param crown Token CROWN.
    /// @param wbnb WBNB BSC.
    /// @param baseURI_ Base URI metadata bộ cũ
    ///        ("https://dragon-bsc.surge.sh/metadata/").
    constructor(
        address initialOwner,
        address agentIdRegistry,
        address crown,
        address wbnb,
        string memory baseURI_
    ) ERC721("Dragon", "DRAGON") Ownable(initialOwner) {
        require(agentIdRegistry != address(0), "Registry zero");
        require(crown != address(0), "CROWN zero");
        require(wbnb != address(0), "WBNB zero");
        AGENT_ID_REGISTRY = agentIdRegistry;
        CROWN = crown;
        WBNB = wbnb;
        baseURI = baseURI_;
    }

    /// @notice Nhận BNB gửi thẳng vào hợp đồng (vd: donate thêm vào pool).
    receive() external payable {}

    function _requireAgent() internal view {
        require(
            IAgentIdRegistryW3(AGENT_ID_REGISTRY).balanceOf(msg.sender) > 0,
            "No Agent ID"
        );
    }

    function _requireMintOpen() internal view {
        require(block.timestamp >= MINT_OPEN, "Mint not open");
        require(block.timestamp < MINT_CLOSE, "Mint closed");
    }

    /// @notice FREE MINT 1 Dragon Wave 3 cho ví giữ Agent ID. Chỉ tốn gas.
    ///         Mỗi ví 1 free, tổng free 100. Ví đã mint free đợt 1/2 vẫn
    ///         được mint free đợt 3.
    function freeMint() external nonReentrant {
        _requireMintOpen();
        _requireAgent();
        require(freeMinted < FREE_SUPPLY, "Free sold out");
        require(
            freeMintedBy[msg.sender] < MAX_FREE_PER_WALLET,
            "Already free minted"
        );
        require(totalMinted < MAX_SUPPLY, "Sold out");
        freeMintedBy[msg.sender] += 1;
        freeMinted += 1;
        totalMinted += 1;
        uint256 tokenId = TOKEN_ID_START + totalMinted - 1;
        _safeMint(msg.sender, tokenId);
        emit Minted(msg.sender, tokenId, true);
    }

    /// @notice PAID MINT Dragon Wave 3: 0,002 BNB/cái, tối đa 3 paid/ví,
    ///         tổng paid 400. Ví đã mint free vẫn mua tiếp tối đa 3 paid
    ///         (tổng tối đa 4 NFT/ví). BNB bán nằm trong hợp đồng chờ
    ///         seedPool() đưa 100% vào pool CROWN/BNB.
    /// @param qty Số NFT muốn mua (1-3, cộng dồn số đã mua <= 3).
    function paidMint(uint256 qty) external payable nonReentrant {
        _requireMintOpen();
        _requireAgent();
        require(qty >= 1, "qty >= 1");
        require(
            paidMintedBy[msg.sender] + qty <= MAX_PAID_PER_WALLET,
            "Max 3 paid per wallet"
        );
        require(paidMinted + qty <= PAID_SUPPLY, "Paid sold out");
        require(totalMinted + qty <= MAX_SUPPLY, "Exceeds supply");
        require(msg.value == PAID_PRICE * qty, "Wrong payment");
        paidMintedBy[msg.sender] += qty;
        paidMinted += qty;
        for (uint256 i = 0; i < qty; i++) {
            totalMinted += 1;
            uint256 tokenId = TOKEN_ID_START + totalMinted - 1;
            _safeMint(msg.sender, tokenId);
            emit Minted(msg.sender, tokenId, false);
        }
    }

    /// @notice Set địa chỉ pair CROWN/BNB sau khi anh tự tạo/thêm pool.
    ///         Owner đổi được nếu set nhầm; mọi lần set đều phát event
    ///         công khai. Tiền chỉ vào được pair đã set qua seedPool().
    function setCrownBnbPair(address pair) external onlyOwner {
        require(pair != address(0), "Pair zero");
        crownBnbPair = pair;
        emit CrownBnbPairSet(pair);
    }

    /// @notice Đưa 100% BNB bán NFT (+ toàn bộ CROWN hợp đồng đang giữ,
    ///         nếu owner nạp vào để ghép tỉ lệ) vào pool CROWN/BNB.
    ///         CHỈ owner gọi được (anh lệnh: không cho ai thêm LP hết trừ
    ///         anh), sau khi mint đóng (hết hạn hoặc bán hết 500) và owner
    ///         đã set pair — tiền chỉ vào được pair, không đi đâu khác,
    ///         không mint LP nên không có LP để cướp.
    ///         Nếu hợp đồng không giữ CROWN nào thì chỉ donate WBNB +
    ///         sync (giá CROWN trong pool tăng theo lượng BNB donate).
    ///         Gọi được nhiều lần với số dư mới phát sinh.
    function seedPool() external onlyOwner nonReentrant {
        require(crownBnbPair != address(0), "Pair not set");
        require(
            block.timestamp >= MINT_CLOSE || totalMinted == MAX_SUPPLY,
            "Mint not closed"
        );
        uint256 bnbBal = address(this).balance;
        require(bnbBal > 0, "Nothing to seed");
        uint256 crownBal = IERC20(CROWN).balanceOf(address(this));
        IWBNBW3(WBNB).deposit{value: bnbBal}();
        uint256 wbnbBal = IERC20(WBNB).balanceOf(address(this));
        require(
            IERC20(WBNB).transfer(crownBnbPair, wbnbBal),
            "WBNB transfer failed"
        );
        if (crownBal > 0) {
            require(
                IERC20(CROWN).transfer(crownBnbPair, crownBal),
                "CROWN transfer failed"
            );
        }
        IUniswapV2PairW3(crownBnbPair).sync();
        emit PoolSeeded(crownBal, wbnbBal, block.timestamp);
    }

    /// @notice Set base URI metadata (bộ cũ).
    function setBaseURI(string calldata newBaseURI) external onlyOwner {
        baseURI = newBaseURI;
        emit BaseURIUpdated(newBaseURI);
    }

    function tokenURI(
        uint256 tokenId
    ) public view override returns (string memory) {
        require(_ownerOf(tokenId) != address(0), "Nonexistent token");
        require(bytes(baseURI).length > 0, "BaseURI not set");
        return string(abi.encodePacked(baseURI, tokenId.toString(), ".json"));
    }
}
