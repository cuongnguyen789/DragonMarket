// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @title DragonClaim — claim 100.000 $DG cho mỗi NFT Dragon đang giữ. (BSC)
/// @notice Mo claim ngay khi mint NFT ket thuc (het hang hoac het 36 gio).
///  Moi vi claim theo so NFT dang giu tai luc claim (so NFT x 100.000 DG,
///  tru phan da claim). Phi claim 0.00001 BNB/lan claim, ve vi chu du an.
///  Han claim = 180 ngay ke tu ngay mo (BAT BIEN).
///  Nap token bang cach chuyen thang DG vao contract nay (khong can approve/fund()).
/// @notice Tong claim toi da: 4.000 NFT x 100.000 = 400.000.000 DG.
interface IERC20 {
    function transfer(address to, uint256 amount) external returns (bool);
    function balanceOf(address account) external view returns (uint256);
}

interface IERC721 {
    function balanceOf(address owner) external view returns (uint256);
}

interface IDragonNFT {
    function mintEnd() external view returns (uint256);
}

contract DragonClaim {
    IERC20 public immutable token;
    IERC721 public immutable nft;
    address public immutable owner;
    uint256 public constant AMOUNT_PER_NFT = 100000 * 1e18;
    uint256 public constant CLAIM_FEE = 0.00001 ether;
    uint256 public constant CLAIM_DAYS = 180;
    uint256 public immutable START_TIME;
    uint256 public immutable CLAIM_DEADLINE;
    mapping(address => uint256) public claimed;

    event Claimed(address indexed user, uint256 amount, uint256 fee);
    event Withdrawn(address indexed owner, uint256 amount);

    constructor(address _token, address _nft, address _owner, uint256 _claimDays) {
        require(_claimDays > 0, "claimDays must be > 0");
        token = IERC20(_token);
        nft = IERC721(_nft);
        owner = _owner;
        START_TIME = IDragonNFT(_nft).mintEnd();
        CLAIM_DEADLINE = START_TIME + _claimDays * 1 days;
    }

    /// @notice So DG vi nay con duoc claim (so NFT dang giu x 100.000 - da claim).
    function claimable(address user) public view returns (uint256) {
        uint256 entitled = nft.balanceOf(user) * AMOUNT_PER_NFT;
        uint256 already = claimed[user];
        return entitled > already ? entitled - already : 0;
    }

    /// @notice Claim toan bo phan con duoc nhan. Chi mo tu START_TIME toi CLAIM_DEADLINE.
    /// @notice Phi claim 0.00001 BNB/lan, chuyen thang ve vi chu du an.
    function claim() external payable {
        require(block.timestamp >= START_TIME, "Claim not open yet");
        require(block.timestamp <= CLAIM_DEADLINE, "Claim closed");
        require(msg.value == CLAIM_FEE, "Wrong claim fee");
        uint256 amount = claimable(msg.sender);
        require(amount > 0, "Nothing to claim");
        claimed[msg.sender] += amount;
        (bool okFee, ) = payable(owner).call{value: CLAIM_FEE}("");
        require(okFee, "Fee transfer failed");
        require(token.transfer(msg.sender, amount), "Transfer failed");
        emit Claimed(msg.sender, amount, CLAIM_FEE);
    }

    /// @notice Sau han claim, chu du an duoc rut so DG con thua ve vi chu.
    function withdrawUnclaimed(uint256 amount) external {
        require(msg.sender == owner, "Not owner");
        require(block.timestamp > CLAIM_DEADLINE, "Claim still open");
        require(token.transfer(owner, amount), "Withdraw failed");
        emit Withdrawn(owner, amount);
    }
}
