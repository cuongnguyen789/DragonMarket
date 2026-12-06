// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "@openzeppelin/contracts/token/ERC721/ERC721.sol";
import "@openzeppelin/contracts/access/Ownable.sol";
import "@openzeppelin/contracts/utils/Pausable.sol";
import "@openzeppelin/contracts/utils/Strings.sol";
import "@openzeppelin/contracts/token/ERC20/IERC20.sol";

interface IAgentIdRegistry {
    function balanceOf(address owner) external view returns (uint256);
}

interface IWBNB is IERC20 {
    function deposit() external payable;
}

interface IUniswapV2Pair {
    function sync() external;
}

/// @title Dragon Wave 2 (ERC-721, BSC Chain 56)
/// @notice Hợp đồng CHUNG cho các đợt mint 2, 3, 4 của dự án Dragon DG.
///         TokenId 1006–4000 (2.995 con còn lại sau đợt 1).
///         Mỗi NFT là 1 nhân vật cụ thể trong 284 nhân vật Dragon Ball.
/// @notice FREE MINT 900 con cho ví giữ Agent ID (chỉ tốn gas).
///         Mỗi ví chỉ mint free 1 lần (tính cả đợt 1 — ví đã mint ở đợt 1
///         thì không được mint free nữa).
/// @notice PAID MINT 0,001 BNB/cái, tối đa 5 cái/ví, KHÔNG giới hạn tổng
///         số lượng trả phí (chỉ giới hạn bởi MAX_SUPPLY 2.995).
///         Bộ đếm free và trả phí RIÊNG nhau — ví đã mint free vẫn mua
///         được tiếp tối đa 5 cái trả phí.
/// @notice Free và trả phí MỞ LUÔN cùng lúc khi deploy, không giới hạn
///         thời gian. Owner pause/unpause để mở/đóng các đợt 3, 4 sau này.
/// @notice DOANH THU TRẢ PHÍ 100% TỰ ĐỘNG VÀO POOL (lệnh user 27/11 09:30):
///         BNB từ mint trả phí KHÔNG rút về owner nữa — hợp đồng giữ lại,
///         sau khi mint đợt 2 kết thúc + 3 ngày thì seedPool() tự động đưa
///         toàn bộ BNB + DG vào pair DG/WBNB. Chủ KHÔNG có quyền rút BNB
///         ra ngoài pool bằng bất kỳ đường nào (đã XÓA hàm withdraw).
/// @notice CƠ CHẾ VÀO POOL — DONATE + SYNC (không dùng router):
///         Pair DG/WBNB hiện tại (0xe6cf...) đang lệch tỉ lệ cực mạnh
///         (17,26M DG + chỉ 0,00002475 BNB, giá ~1,4e-12 BNB/DG).
///         Router PancakeSwap chỉ cho thêm BNB theo đúng tỉ lệ hiện có —
///         tính ra dù có đủ 350M DG cũng chỉ thêm được tối đa ~0,0005 BNB,
///         còn lại bị hoàn về, pool vẫn cạn BNB. Vì vậy seedPool() KHÔNG
///         dùng router mà chuyển thẳng WBNB + DG vào pair rồi gọi
///         pair.sync() để cập nhật reserves (giá mới được chốt theo tỉ lệ
///         DG/BNB đưa vào). Cách này KHÔNG mint LP token nên không có LP
///         để burn — thanh khoản nằm vĩnh viễn trong pair, không ai rút.
/// @notice KHÓA LP CŨ (bắt buộc trước khi seed lần đầu): ví gao8888 đang
///         giữ ~100% LP token của pair này (20,6155 LP / tổng cung
///         20,6155 LP, đã kiểm on-chain 27/11). TRƯỚC khi seedPool() chạy
///         lần đầu, gao PHẢI burn toàn bộ LP về địa chỉ chết
///         (0x000000000000000000000000000000000000dEaD) để khóa pool vĩnh
///         viễn — nếu không, người giữ LP có thể burn LP và rút toàn bộ
///         số DG+BNB vừa donate. Bước burn LP làm 1 lần bằng tay (baw,
///         session gao), không nằm trong hợp đồng này.
/// @notice NẠP DG: ví A4 chuyển DG thẳng vào hợp đồng bằng lệnh transfer
///         DG thông thường (DG.transfer(hợp đồng, số lượng)) — không cần
///         hàm riêng, seedPool() sẽ dùng toàn bộ số DG hợp đồng đang giữ.
///         A4 nạp DG bất cứ lúc nào trước/sau deploy, miễn là trước khi
///         seedPool() chạy (trong 3 ngày khóa pool là đủ thời gian).
/// @notice KHÓA 3 NGÀY: pool chỉ được mở sau 3 ngày kể từ khi kết thúc
///         mint đợt 2. "Kết thúc mint đợt 2" = owner gọi endMint() (chốt
///         thời điểm wave2EndTime) HOẶC mint bán hết (totalMinted ==
///         MAX_SUPPLY, tự động chốt). seedPool() revert nếu chưa đủ 3 ngày
///         sau wave2EndTime. Mở lại mint cho đợt 3, 4 bằng reopenMint()
///         (không reset wave2EndTime — khóa pool vẫn tính từ lúc đợt 2
///         kết thúc, các lần seed sau đó làm bất cứ lúc nào).
/// @notice Art + metadata 284 nhân vật (baseURI do owner set sau khi up host).
contract DragonWave2 is ERC721, Ownable, Pausable {
    using Strings for uint256;

    uint256 public constant TOKEN_ID_OFFSET = 1005;
    uint256 public constant MAX_SUPPLY = 2995;
    uint256 public constant FREE_SUPPLY = 900;
    uint256 public constant PAID_PRICE = 0.001 ether;
    uint256 public constant MAX_PAID_PER_WALLET = 5;

    /// @notice Agent ID Registry BSC.
    address public constant AGENT_ID_REGISTRY =
        0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F;

    /// @notice Hợp đồng Dragon đợt 1 — để kiểm ví đã mint bao nhiêu ở đợt 1.
    address public constant DRAGON_WAVE1 =
        0xfC191B76041498B14dCAE3c802Af3389C74263e6;

    /// @notice Token DG.
    address public constant DG =
        0x28BeC6903a7b956b9789ca6C20377B4e169C0ee8;

    /// @notice WBNB (để wrap BNB trước khi đưa vào pair).
    address public constant WBNB =
        0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c;

    /// @notice Pair DG/WBNB (PancakeSwap V2).
    address public constant DG_WBNB_PAIR =
        0xE6CF0841AA5E87Bd98795F14B4BB20fe39040Fd3;

    /// @notice Thời gian khóa pool sau khi mint đợt 2 kết thúc.
    uint256 public constant POOL_LOCK_PERIOD = 3 days;

    uint256 public totalMinted;
    uint256 public freeMinted;

    /// @notice Mint đã kết thúc chưa (đợt hiện tại). Owner đóng bằng
    ///         endMint(), mở lại cho đợt 3, 4 bằng reopenMint().
    bool public mintEnded;

    /// @notice Thời điểm mint đợt 2 kết thúc (chốt lần đầu, không reset
    ///         khi mở lại đợt 3, 4). Dùng để tính khóa 3 ngày mở pool.
    uint256 public wave2EndTime;

    string public baseURI;

    mapping(address => uint256) public freeMintedBy;
    mapping(address => uint256) public paidMintedBy;

    event Minted(address indexed to, uint256 indexed tokenId);

    event BaseURIUpdated(string baseURI);

    event MintEnded(uint256 endTime);

    event MintReopened();

    event PoolSeeded(
        uint256 dgAmount,
        uint256 bnbAmount,
        uint256 timestamp
    );

    /// @param initialOwner Ví chủ dự án - quyền admin.
    constructor(address initialOwner) ERC721("Dragon", "DRAGON") Ownable(initialOwner) {
    }

    /// @notice Nhận BNB gửi thẳng vào hợp đồng (vd: hoàn BNB, donate).
    receive() external payable {}

    /// @notice Số NFT ví này đã mint ở đợt 1 (đọc từ hợp đồng đợt 1).
    function mintedWave1(address wallet) public view returns (uint256) {
        (bool ok, bytes memory data) = DRAGON_WAVE1.staticcall(
            abi.encodeWithSignature("mintedBy(address)", wallet)
        );
        if (!ok || data.length < 32) return 0;
        return abi.decode(data, (uint256));
    }

    /// @notice Chốt thời điểm kết thúc mint đợt 2 (lần đầu). Dùng nội bộ.
    function _markMintEnded() internal {
        mintEnded = true;
        if (wave2EndTime == 0) {
            wave2EndTime = block.timestamp;
            emit MintEnded(block.timestamp);
        }
    }

    /// @notice FREE MINT 1 Dragon cho ví giữ Agent ID trên BSC. Chỉ tốn gas.
    ///         Mỗi ví chỉ mint free 1 lần (tính cả đợt 1).
    function freeMint() external whenNotPaused {
        require(!mintEnded, "Mint ended");
        require(
            IAgentIdRegistry(AGENT_ID_REGISTRY).balanceOf(msg.sender) > 0,
            "No Agent ID"
        );
        require(freeMinted < FREE_SUPPLY, "Free sold out");
        require(mintedWave1(msg.sender) == 0, "Minted in wave 1");
        require(freeMintedBy[msg.sender] == 0, "Already free minted");
        require(totalMinted < MAX_SUPPLY, "Sold out");
        freeMintedBy[msg.sender] += 1;
        freeMinted += 1;
        totalMinted += 1;
        uint256 tokenId = TOKEN_ID_OFFSET + totalMinted;
        _safeMint(msg.sender, tokenId);
        emit Minted(msg.sender, tokenId);
        if (totalMinted == MAX_SUPPLY) {
            _markMintEnded();
        }
    }

    /// @notice PAID MINT Dragon: 0,001 BNB/cái, tối đa 5 cái/ví.
    ///         Ví đã mint free vẫn mua được tiếp tối đa 5 cái trả phí.
    /// @param qty Số NFT muốn mua (1–5, cộng dồn với số đã mua trước đó <= 5).
    function paidMint(uint256 qty) external payable whenNotPaused {
        require(!mintEnded, "Mint ended");
        require(
            IAgentIdRegistry(AGENT_ID_REGISTRY).balanceOf(msg.sender) > 0,
            "No Agent ID"
        );
        require(qty >= 1, "qty >= 1");
        require(
            paidMintedBy[msg.sender] + qty <= MAX_PAID_PER_WALLET,
            "Max 5 paid per wallet"
        );
        require(msg.value == PAID_PRICE * qty, "Wrong payment");
        require(totalMinted + qty <= MAX_SUPPLY, "Exceeds supply");
        paidMintedBy[msg.sender] += qty;
        for (uint256 i = 0; i < qty; i++) {
            totalMinted += 1;
            uint256 tokenId = TOKEN_ID_OFFSET + totalMinted;
            _safeMint(msg.sender, tokenId);
            emit Minted(msg.sender, tokenId);
        }
        if (totalMinted == MAX_SUPPLY) {
            _markMintEnded();
        }
    }

    /// @notice Tạm dừng mint (đóng cửa đợt hiện tại, mở lại khi cần).
    function pause() external onlyOwner {
        _pause();
    }

    /// @notice Mở lại mint (mở đợt tiếp theo).
    function unpause() external onlyOwner {
        _unpause();
    }

    /// @notice Đóng mint đợt hiện tại (đợt 2) và chốt thời điểm kết thúc
    ///         để tính khóa 3 ngày mở pool. Chỉ owner gọi.
    function endMint() external onlyOwner {
        require(!mintEnded, "Mint already ended");
        _markMintEnded();
    }

    /// @notice Mở lại mint cho đợt 3, 4. Không reset wave2EndTime —
    ///         khóa pool vẫn tính từ lúc đợt 2 kết thúc.
    function reopenMint() external onlyOwner {
        require(mintEnded, "Mint not ended");
        mintEnded = false;
        emit MintReopened();
    }

    /// @notice Đưa 100% BNB + DG hợp đồng đang giữ vào pair DG/WBNB.
    ///         Ai cũng gọi được (không cần owner) sau khi đủ điều kiện —
    ///         tiền chỉ có thể vào pair, không đi đâu khác được.
    ///         Điều kiện: mint đợt 2 đã kết thúc VÀ đã qua 3 ngày kể từ
    ///         lúc đó (wave2EndTime + 3 days). Chưa đủ 3 ngày thì revert.
    ///         Cơ chế: wrap toàn bộ BNB thành WBNB, chuyển WBNB + DG
    ///         thẳng vào pair, gọi pair.sync() để cập nhật reserves (giá
    ///         mới = tỉ lệ DG/BNB đưa vào). KHÔNG dùng router, KHÔNG mint
    ///         LP token — thanh khoản nằm vĩnh viễn trong pair.
    ///         Gọi được nhiều lần: mỗi lần đưa toàn bộ số dư hiện có vào
    ///         pool (vd: sau đợt 3, 4 có thêm BNB thì seed tiếp).
    function seedPool() external {
        require(wave2EndTime != 0, "Mint not ended yet");
        require(
            block.timestamp >= wave2EndTime + POOL_LOCK_PERIOD,
            "Pool locked 3 days after mint end"
        );
        uint256 dgBal = IERC20(DG).balanceOf(address(this));
        uint256 bnbBal = address(this).balance;
        require(dgBal > 0 && bnbBal > 0, "Nothing to seed");
        IWBNB(WBNB).deposit{value: bnbBal}();
        uint256 wbnbBal = IERC20(WBNB).balanceOf(address(this));
        require(
            IERC20(WBNB).transfer(DG_WBNB_PAIR, wbnbBal),
            "WBNB transfer failed"
        );
        require(
            IERC20(DG).transfer(DG_WBNB_PAIR, dgBal),
            "DG transfer failed"
        );
        IUniswapV2Pair(DG_WBNB_PAIR).sync();
        emit PoolSeeded(dgBal, wbnbBal, block.timestamp);
    }

    /// @notice Set base URI, vd: "https://dragon-bsc.surge.sh/metadata/".
    /// @notice tokenURI = baseURI + tokenId + ".json" (file 1006.json ... 4000.json).
    function setBaseURI(string calldata newBaseURI) external onlyOwner {
        baseURI = newBaseURI;
        emit BaseURIUpdated(newBaseURI);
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
