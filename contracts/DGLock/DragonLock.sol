// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "@openzeppelin/contracts/token/ERC20/IERC20.sol";

/// @title DragonLock — khoa 200M DG trong 180 ngay (BSC Chain 56)
/// @notice Hop dong giu DG, chi nguoi nhan (vi chu du an) moi rut duoc, va chi SAU releaseTime.
/// @notice Khong ai rut som duoc, khong doi duoc releaseTime, khong doi duoc nguoi nhan.
/// @notice Cach dung: vi chu gui 200M DG vao hop dong nay; sau 180 ngay goi release() de nhan lai.
contract DragonLock {
    IERC20 public immutable token;
    address public immutable beneficiary;
    uint256 public immutable releaseTime;

    event Released(address indexed beneficiary, uint256 amount);

    /// @param _token Dia chi token DG.
    /// @param _beneficiary Vi chu du an (nhan lai token sau khi mo khoa).
    /// @param _releaseTime Thoi gian mo khoa (unix timestamp) = luc deploy + 180 ngay.
    constructor(address _token, address _beneficiary, uint256 _releaseTime) {
        require(_releaseTime > block.timestamp, "Release in past");
        token = IERC20(_token);
        beneficiary = _beneficiary;
        releaseTime = _releaseTime;
    }

    /// @notice Sau releaseTime, nguoi nhan rut toan bo DG trong hop dong.
    function release() external {
        require(block.timestamp >= releaseTime, "Still locked");
        require(msg.sender == beneficiary, "Only beneficiary");
        uint256 amount = token.balanceOf(address(this));
        require(amount > 0, "Empty");
        require(token.transfer(beneficiary, amount), "Transfer failed");
        emit Released(beneficiary, amount);
    }
}
