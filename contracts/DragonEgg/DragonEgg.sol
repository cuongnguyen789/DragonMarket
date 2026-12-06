// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

import "@openzeppelin/contracts/token/ERC721/ERC721.sol";
import "@openzeppelin/contracts/access/Ownable.sol";
import "@openzeppelin/contracts/utils/ReentrancyGuard.sol";

/// @title DragonEgg — NFT trung rong (gacha kin) + chia tien ban cho nguoi giu rong con
/// @notice 1.000 trung: 500 free + 500 tra phi 0,005 BNB. Moi vi toi da 1 free + 1 tra phi.
///  Mint BAT BUOC phai co Binance Agent ID (giong mint W2 va Arena) — vi khong co
///  Agent ID thi ca freeMint va paidMint deu revert "No Agent ID".
///  Mint dong 08/12/2026 00:00 UTC. Khoa giao dich den 08/12/2026 00:00 UTC.
///  No sau 24h tu luc mint; do hiem quay LUC NO bang blockhash (60/25/12/3),
///  khong luu truoc, khong lo qua view function.
///  No: DOT trung va mint 1 BabyDragon cho nguoi no. No KHONG can Agent ID
///  (nguoi no da co Agent ID luc mint).
///  CHIA TIEN (ban v2 — lam lai 04/12/2026): tien ban trung tra phi (toi da 2,5 BNB)
///  + tien owner nap them (depositBNB) vao hop dong nay, chia cho TAT CA nguoi giu
///  BabyDragon theo bac hiem: Common 1 / Rare 2,4 / Epic 5 / Legendary 20
///  (luu x10 so nguyen: 10 / 24 / 50 / 200). Chi rong con moi claim duoc —
///  trung chua no khong tinh duoc vi chua biet bac.
///  Claim mo SAU KHI mint ket thuc 08/12/2026 00:00 UTC. Ai muon lay thi TU goi
///  claim(tokenIds) — khong ai gui ho. Moi con rong claim duoc NHIEU LAN:
///  tien moi vao thi claim them duoc phan moi.
///  Han claim 30 ngay: phan tien nao khong claim trong 30 ngay ke tu luc co the
///  claim thi het han, tro lai pot va chia lai cung dot nap tien tiep theo,
///  theo dung ti le ban dau. (Dot 1: claimable 08/12, han 07/01/2027.)
///  CHI CHO TIEN VAO, KHONG RUT RA: owner KHONG co ham withdraw — tien chi ra
///  khoi hop dong bang duong claim cua nguoi giu. Owner chi nap them (depositBNB)
///  va setBabyDragon / setBaseURI.
///  TIEN CHI CHIA THEO DO HIEM CUA RONG, KHONG CHIA THEO TRUNG: trung chua no
///  trong so 0, khong tich luy gi ca. Tien ban vao trong luc mint (04-08/12)
///  nam cho, den 08/12 moi bat dau tich luy cho rong con DA NO, theo bac cua
///  tung con. Rong no SAU 08/12 khong duoc phan tien vao truoc luc no no
///  (moc claim = acc luc no). Tien nap them sau 08/12 tich luy cung cach.
///  Moc claim ghi theo CON RONG (tokenId), khong theo vi — claim roi thi chuyen
///  vi khac cung khong claim lai duoc phan do; vi moi chi claim duoc phan tien
///  vao sau luc chuyen.
interface IBabyDragon {
    function mint(address to, uint8 tier, uint256[4] calldata stats) external returns (uint256);
    function ownerOf(uint256 tokenId) external view returns (address);
    function totalMinted() external view returns (uint256);
    function tierOf(uint256 tokenId) external view returns (uint8);
}

/// @notice Agent ID Registry BSC — giong DragonWave2.sol va DragonArena.sol.
///  balanceOf(vi) > 0 thi vi do co Agent ID.
interface IAgentIdRegistry {
    function balanceOf(address owner) external view returns (uint256);
}

contract DragonEgg is ERC721, Ownable, ReentrancyGuard {
    uint256 public constant MAX_SUPPLY = 1000;
    uint256 public constant FREE_SUPPLY = 500;
    uint256 public constant PAID_SUPPLY = 500;
    uint256 public constant PAID_PRICE = 0.005 ether;
    uint256 public constant MAX_FREE_PER_WALLET = 1;
    uint256 public constant MAX_PAID_PER_WALLET = 1;

    /// @notice Dong mint 08/12/2026 00:00 UTC.
    uint256 public constant MINT_CLOSE_TIME = 1796688000;
    /// @notice Mo mint 04/12/2026 20:00 +07 (= 13:00 UTC). Ghi cung, khong doi duoc.
    ///  Deploy truoc gio mo van duoc — mint tu mo dung gio, khong can ai bam.
    uint256 public constant MINT_START_TIME = 1796389200;
    /// @notice Mo giao dich 08/12/2026 00:00 UTC.
    uint256 public constant TRANSFER_UNLOCK_TIME = 1796688000;

    uint256 public constant HATCH_DELAY = 24 hours;

    /// @notice Claim mo cung luc mint dong (08/12/2026 00:00 UTC).
    uint256 public constant CLAIM_OPEN_TIME = 1796688000;
    /// @notice Han claim moi phan tien: 30 ngay ke tu luc phan do co the claim.
    uint256 public constant CLAIM_WINDOW = 30 days;

    /// @notice Trong so theo bac, nhan 10 de tranh so thap phan:
    ///  Common 10 (=1), Rare 24 (=2,4), Epic 50 (=5), Legendary 200 (=20).
    uint256 public constant WEIGHT_COMMON = 10;
    uint256 public constant WEIGHT_RARE = 24;
    uint256 public constant WEIGHT_EPIC = 50;
    uint256 public constant WEIGHT_LEGENDARY = 200;

    /// @notice Do chinh xac cua bo tich luy thuong theo trong so.
    uint256 public constant ACC_SCALE = 1e18;

    /// @notice Agent ID Registry BSC (giong W2/Arena). Mint bat buoc co Agent ID.
    address public constant AGENT_ID_REGISTRY =
        0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F;

    uint256 public totalMinted;
    uint256 public freeMinted;
    uint256 public paidMinted;

    mapping(address => uint256) public freeMintedBy;
    mapping(address => uint256) public paidMintedBy;
    /// @notice Thoi diem mint cua moi trung (de tinh 24h cho no). Chi tiet nay khong lo do hiem.
    mapping(uint256 => uint256) public hatchTimeOf;
    mapping(uint256 => bool) public hatched;

    /// @notice Dia chi hop dong BabyDragon. Set 1 lan duy nhat boi owner sau khi deploy.
    address public babyDragon;

    string private _baseTokenURI;

    // ---- Chia tien: bo tich luy thuong theo trong so ----
    /// @notice Thuong tich luy tren 1 don vi trong so (nhan ACC_SCALE).
    uint256 public accRewardPerWeight;
    /// @notice Tong trong so hien tai: CHI rong con DA NO, theo bac cua tung con.
    ///  Trung chua no trong so 0 — khong tich luy gi.
    uint256 public totalWeight;
    /// @notice Tong tien dang cho claim trong cua so hien tai.
    uint256 public totalPending;
    /// @notice Tien da vao hop dong nhung chua phan bo (vao truoc 08/12, hoac
    ///  luc chua co rong con nao) — den 08/12 moi bat dau tich luy theo bac.
    uint256 public unallocatedBNB;

    /// @notice Cua so claim hien tai: id, moc acc luc bat dau, han chot.
    uint256 public windowId;
    uint256 public windowStartAcc;
    uint256 public windowDeadline;

    /// @notice Moc acc cua rong con luc claim gan nhat (hoac luc no).
    mapping(uint256 => uint256) public rewardDebt;
    /// @notice Cua so ma rewardDebt duoc set.
    mapping(uint256 => uint256) public debtWindow;

    event EggMinted(address indexed minter, uint256 indexed tokenId, bool indexed isFree);
    event Hatched(address indexed owner, uint256 indexed eggId, uint256 indexed babyId, uint8 tier);
    event BabyDragonSet(address indexed babyDragon);
    event Deposited(address indexed from, uint256 amount);
    event Claimed(address indexed claimer, uint256 indexed babyId, uint256 amount);
    event WindowRolled(uint256 indexed windowId, uint256 expired, uint256 deposited);

    constructor(string memory baseURI_) ERC721("DragonEgg", "EGG") Ownable(msg.sender) {
        _baseTokenURI = baseURI_;
    }

    /// @notice Mint free: 1 cai/vi, chi khi con suat free va chua dong mint.
    ///  Bat buoc vi co Agent ID (giong W2).
    function freeMint() external nonReentrant {
        require(block.timestamp >= MINT_START_TIME, "Mint not open");
        require(block.timestamp < MINT_CLOSE_TIME, "Mint closed");
        require(
            IAgentIdRegistry(AGENT_ID_REGISTRY).balanceOf(msg.sender) > 0,
            "No Agent ID"
        );
        require(freeMinted < FREE_SUPPLY, "Free sold out");
        require(freeMintedBy[msg.sender] < MAX_FREE_PER_WALLET, "Already free minted");
        require(totalMinted < MAX_SUPPLY, "Sold out");
        freeMintedBy[msg.sender] += 1;
        freeMinted += 1;
        _mintEgg(msg.sender, false);
    }

    /// @notice Mint tra phi: 0,005 BNB, 1 cai/vi. Tien ban vao pot chia cho nguoi giu rong.
    ///  Bat buoc vi co Agent ID (giong W2 — ca free va paid deu can Agent ID).
    function paidMint() external payable nonReentrant {
        require(block.timestamp >= MINT_START_TIME, "Mint not open");
        require(block.timestamp < MINT_CLOSE_TIME, "Mint closed");
        require(
            IAgentIdRegistry(AGENT_ID_REGISTRY).balanceOf(msg.sender) > 0,
            "No Agent ID"
        );
        require(msg.value == PAID_PRICE, "Must send exactly 0.005 BNB");
        require(paidMintedBy[msg.sender] < MAX_PAID_PER_WALLET, "Already paid minted");
        require(totalMinted < MAX_SUPPLY, "Sold out");
        require(paidMinted < PAID_SUPPLY, "Paid sold out");
        paidMintedBy[msg.sender] += 1;
        paidMinted += 1;
        _mintEgg(msg.sender, true);
        _accrue(PAID_PRICE);
    }

    function _mintEgg(address to, bool isFree) internal {
        totalMinted += 1;
        uint256 tokenId = totalMinted;
        hatchTimeOf[tokenId] = block.timestamp;
        // Trung chua no trong so 0 — khong tich luy gi tu tien ban / nap them.
        _safeMint(to, tokenId);
        emit EggMinted(to, tokenId, isFree);
    }

    /// @notice Gan dia chi BabyDragon, chi 1 lan. Deploy: Egg -> BabyDragon(egg) -> setBabyDragon(baby).
    function setBabyDragon(address baby_) external onlyOwner {
        require(babyDragon == address(0), "Baby already set");
        require(baby_ != address(0), "Zero address");
        babyDragon = baby_;
        emit BabyDragonSet(baby_);
    }

    /// @notice Chi owner duoc doi base URI (vd doi noi host metadata trung kin).
    function setBaseURI(string calldata baseURI_) external onlyOwner {
        _baseTokenURI = baseURI_;
    }

    // ---- Nap tien + chia tien ----

    /// @notice Trong so cua 1 bac (nhan 10).
    function weightOfTier(uint8 tier) public pure returns (uint256) {
        if (tier == 0) return WEIGHT_COMMON;
        if (tier == 1) return WEIGHT_RARE;
        if (tier == 2) return WEIGHT_EPIC;
        return WEIGHT_LEGENDARY;
    }

    /// @notice Gio mo claim (08/12/2026 00:00 UTC).
    function claimOpenTime() public pure returns (uint256) {
        return CLAIM_OPEN_TIME;
    }

    /// @notice Han chot cua so claim hien tai. Chua co cua so nao thi tra han
    ///  chot danh nghia cua dot 1: 08/12 + 30 ngay = 07/01/2027.
    function claimDeadline() public view returns (uint256) {
        if (windowDeadline != 0) return windowDeadline;
        return CLAIM_OPEN_TIME + CLAIM_WINDOW;
    }

    /// @notice Owner nap them BNB vao pot chia. Chi owner, nap luc nao cung duoc.
    ///  Tien nap them + phan het han chua claim se chia lai theo ti le ban dau.
    function depositBNB() external payable onlyOwner nonReentrant {
        require(msg.value > 0, "No value");
        _accrue(msg.value);
        emit Deposited(msg.sender, msg.value);
    }

    /// @notice Dua tien moi vao bo tich luy — CHI tu 08/12 (CLAIM_OPEN_TIME) tro di.
    ///  Tien vao truoc 08/12 nam cho trong unallocatedBNB. Neu cua so cu da het
    ///  han 30 ngay, phan chua claim cua cua so cu tro lai pot va chia lai cung
    ///  dot tien moi, theo dung ti le ban dau.
    function _accrue(uint256 amount) internal {
        if (block.timestamp < CLAIM_OPEN_TIME) {
            // Truoc 08/12: tien ban / nap them chua tich luy — de den 08/12.
            unallocatedBNB += amount;
            return;
        }
        uint256 amt = amount + unallocatedBNB;
        unallocatedBNB = 0;
        if (amt == 0) return;
        if (totalWeight == 0) {
            // Chua co rong con nao no: giu lai, dot sau co rong se chia.
            unallocatedBNB = amt;
            return;
        }
        if (windowDeadline != 0 && block.timestamp > windowDeadline) {
            // Cua so cu het han: toan bo phan chua claim tro lai pot.
            uint256 expired = totalPending;
            totalPending = 0;
            windowId += 1;
            windowStartAcc = accRewardPerWeight;
            windowDeadline = block.timestamp + CLAIM_WINDOW;
            uint256 toDistribute = amt + expired;
            accRewardPerWeight += (toDistribute * ACC_SCALE) / totalWeight;
            totalPending += toDistribute;
            emit WindowRolled(windowId, expired, amt);
        } else {
            if (windowDeadline == 0) {
                // Cua so dau tien: tien ban mint, han 30 ngay ke tu luc mo claim.
                windowStartAcc = accRewardPerWeight;
                uint256 start = block.timestamp > MINT_CLOSE_TIME
                    ? block.timestamp
                    : MINT_CLOSE_TIME;
                windowDeadline = start + CLAIM_WINDOW;
            }
            accRewardPerWeight += (amt * ACC_SCALE) / totalWeight;
            totalPending += amt;
        }
    }

    /// @notice Phan bo so tien chua phan bo (vao truoc 08/12) cho rong con DA NO.
    ///  Chi goi khi cua so hien tai chua het han — het han thi de dot nap tien
    ///  tiep theo roll cua so (claim / hatch khong tu roll).
    function _distributeUnallocated() internal {
        if (block.timestamp < CLAIM_OPEN_TIME) return;
        if (unallocatedBNB == 0 || totalWeight == 0) return;
        if (windowDeadline != 0 && block.timestamp > windowDeadline) return;
        _accrue(0);
    }

    /// @notice Acc hieu dung luc nay: gom ca phan chua phan bo neu no se duoc
    ///  chia ngay (view — khong doi state). Dung cho pendingOf / moc no.
    function _effectiveAcc() internal view returns (uint256) {
        if (block.timestamp < CLAIM_OPEN_TIME) return accRewardPerWeight;
        if (unallocatedBNB == 0 || totalWeight == 0) return accRewardPerWeight;
        if (windowDeadline != 0 && block.timestamp > windowDeadline) return accRewardPerWeight;
        return accRewardPerWeight + (unallocatedBNB * ACC_SCALE) / totalWeight;
    }

    /// @notice Phan tien 1 rong con co the claim luc nay (0 neu chua mo claim,
    ///  het han, hoac chua co tien). Chi tinh phan trong cua so hien tai.
    function _pendingOf(uint256 babyId) internal view returns (uint256) {
        if (babyDragon == address(0)) return 0;
        if (babyId == 0 || babyId > IBabyDragon(babyDragon).totalMinted()) return 0;
        if (block.timestamp < MINT_CLOSE_TIME) return 0;
        if (windowDeadline != 0 && block.timestamp > windowDeadline) return 0;
        uint256 w = weightOfTier(IBabyDragon(babyDragon).tierOf(babyId));
        uint256 d = debtWindow[babyId] == windowId ? rewardDebt[babyId] : windowStartAcc;
        uint256 effAcc = _effectiveAcc();
        uint256 diff = effAcc > d ? effAcc - d : 0;
        return (w * diff) / ACC_SCALE;
    }

    /// @notice Xem phan claim duoc cua 1 rong con (view, khong ton gas).
    function pendingOf(uint256 babyId) external view returns (uint256) {
        return _pendingOf(babyId);
    }

    /// @notice Tu claim: chu rong goi de lay phan cua minh. 1 lenh claim duoc
    ///  nhieu con (do gas). Chi claim duoc phan trong cua so hien tai, truoc han.
    ///  Moc claim ghi theo CON RONG — claim roi thi chuyen vi khac cung khong
    ///  claim lai duoc phan do; vi moi chi claim duoc phan tien vao sau luc chuyen.
    function claim(uint256[] calldata tokenIds) external nonReentrant {
        require(block.timestamp >= MINT_CLOSE_TIME, "Claims not open");
        // Phan bo tien chua phan bo (vao truoc 08/12) truoc khi tinh pending.
        _distributeUnallocated();
        require(windowDeadline != 0 && block.timestamp <= windowDeadline, "Claim window closed");
        uint256 total;
        for (uint256 i = 0; i < tokenIds.length; i++) {
            uint256 id = tokenIds[i];
            require(IBabyDragon(babyDragon).ownerOf(id) == msg.sender, "Not baby owner");
            uint256 p = _pendingOf(id);
            if (p == 0) continue;
            rewardDebt[id] = accRewardPerWeight;
            debtWindow[id] = windowId;
            total += p;
            emit Claimed(msg.sender, id, p);
        }
        require(total > 0, "Nothing to claim");
        totalPending -= total;
        (bool ok, ) = msg.sender.call{value: total}("");
        require(ok, "Transfer failed");
    }

    /// @notice No trung: sau 24h tu luc mint. Dot trung, mint 1 BabyDragon.
    ///  Do hiem quay bang blockhash LUC NO (block hien tai - 1) tron voi nguoi no,
    ///  tokenId va thoi gian — giong cach ho cau dung blockhash. Ti le: 60/25/12/3.
    ///  Rong no sau 08/12 khong duoc phan tien vao truoc luc no no.
    function hatch(uint256 tokenId) external nonReentrant {
        require(ownerOf(tokenId) == msg.sender, "Not egg owner");
        require(!hatched[tokenId], "Already hatched");
        require(block.timestamp >= hatchTimeOf[tokenId] + HATCH_DELAY, "Too early to hatch");
        require(babyDragon != address(0), "Baby not set");

        bytes32 seed = keccak256(
            abi.encodePacked(blockhash(block.number - 1), msg.sender, tokenId, block.timestamp)
        );
        uint256 r = uint256(seed) % 100;
        uint8 tier;
        if (r < 60) tier = 0; // Common
        else if (r < 85) tier = 1; // Rare
        else if (r < 97) tier = 2; // Epic
        else tier = 3; // Legendary

        uint256[4] memory stats = _rollStats(tier, seed);

        // Tien chua phan bo (vao truoc 08/12) chia cho rong con DA NO truoc —
        // con no sau khong duoc phan tien vao truoc luc no no.
        _distributeUnallocated();

        hatched[tokenId] = true;
        _burn(tokenId);
        uint256 babyId = IBabyDragon(babyDragon).mint(msg.sender, tier, stats);
        totalWeight += weightOfTier(tier);
        // Moc claim = acc hieu dung luc no (gom ca phan chua phan bo): rong
        // khong duoc back-pay phan tien vao truoc luc no no.
        rewardDebt[babyId] = _effectiveAcc();
        debtWindow[babyId] = windowId;
        emit Hatched(msg.sender, tokenId, babyId, tier);
    }

    /// @notice Chi so rong con. Power goc theo bac: 10/15/20/30, dao dong +-20%.
    ///  Attack/defense/speed dao dong nhe theo bac. Cong thuc tam thoi — can bang
    ///  game se chot sau; chi so chi luu on-chain de dung sau.
    function _rollStats(uint8 tier, bytes32 seed) internal pure returns (uint256[4] memory stats) {
        uint256 basePower = tier == 0 ? 10 : tier == 1 ? 15 : tier == 2 ? 20 : 30;
        uint256 rPower = uint256(keccak256(abi.encodePacked(seed, uint256(1))));
        uint256 rAtk = uint256(keccak256(abi.encodePacked(seed, uint256(2))));
        uint256 rDef = uint256(keccak256(abi.encodePacked(seed, uint256(3))));
        uint256 rSpd = uint256(keccak256(abi.encodePacked(seed, uint256(4))));
        stats[0] = (basePower * (80 + (rPower % 41))) / 100; // power: base +-20%
        stats[1] = 5 + uint256(tier) * 3 + (rAtk % 6); // attack
        stats[2] = 5 + uint256(tier) * 3 + (rDef % 6); // defense
        stats[3] = 5 + uint256(tier) * 2 + (rSpd % 8); // speed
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

    /// @notice Truoc khi no, moi trung deu tra CHUNG 1 metadata trung kin (sealed.json):
    ///  1 hinh trung kin + khong ghi bac. Sau khi no trung bi dot nen tokenURI revert.
    function tokenURI(uint256 tokenId) public view override returns (string memory) {
        _requireOwned(tokenId);
        return string.concat(_baseTokenURI, "sealed.json");
    }

    function _baseURI() internal view override returns (string memory) {
        return _baseTokenURI;
    }
}
