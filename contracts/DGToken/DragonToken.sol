// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "@openzeppelin/contracts/token/ERC20/ERC20.sol";

/// @title DG token (ERC-20, BSC Chain 56)
/// @notice Tong cung 1.000.000.000 DG, mint toan bo cho vi chu du an luc deploy.
/// @notice Token thuan ERC-20, khong thue, khong blacklist, khong mint them.
/// @notice Cau truc y het NURUToken (BSC, da verify Sourcify exact), chi doi ten/symbol.
contract DragonToken is ERC20 {
    uint256 public constant TOTAL_SUPPLY = 1_000_000_000 * 10 ** 18;

    /// @param initialHolder Vi chu du an - nhan toan bo 1B DG luc deploy.
    constructor(address initialHolder) ERC20("DG", "DG") {
        _mint(initialHolder, TOTAL_SUPPLY);
    }
}
