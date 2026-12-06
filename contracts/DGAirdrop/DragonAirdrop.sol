// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @title DragonAirdrop — phát DG miễn phí riêng cho người giữ NFT đợt 2 (BSC)
/// @notice Chủ dự án nạp DG vào hợp đồng này, rồi gọi distribute() theo đợt.
///  Người nhận không cần làm gì — DG chuyển thẳng vào ví họ.
/// @notice Mỗi ví nhận đúng 1 lần theo danh sách snapshot (chủ gọi distribute
///  với danh sách ví; hợp đồng KHÔNG tự kiểm tra NFT — danh sách do chủ chốt).
import "@openzeppelin/contracts/token/ERC20/IERC20.sol";

contract DragonAirdrop {
    IERC20 public immutable token;
    address public immutable owner;

    event Distributed(address indexed to, uint256 amount);
    event Withdrawn(address indexed owner, uint256 amount);

    constructor(address _token, address _owner) {
        require(_token != address(0) && _owner != address(0), "Zero address");
        token = IERC20(_token);
        owner = _owner;
    }

    /// @notice Phát amountEach DG cho từng ví trong recipients (1 đợt).
    ///  Chỉ owner gọi được. DG phải có sẵn trong hợp đồng trước.
    function distribute(address[] calldata recipients, uint256 amountEach) external {
        require(msg.sender == owner, "Not owner");
        uint256 total = recipients.length * amountEach;
        require(token.balanceOf(address(this)) >= total, "Insufficient balance");
        for (uint256 i = 0; i < recipients.length; i++) {
            require(recipients[i] != address(0), "Zero recipient");
            require(token.transfer(recipients[i], amountEach), "Transfer failed");
            emit Distributed(recipients[i], amountEach);
        }
    }

    /// @notice Chủ rút DG thừa về sau khi phát xong.
    function withdraw(uint256 amount) external {
        require(msg.sender == owner, "Not owner");
        require(token.transfer(owner, amount), "Withdraw failed");
        emit Withdrawn(owner, amount);
    }
}
