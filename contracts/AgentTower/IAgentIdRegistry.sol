// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

/// @notice Minimal interface of the Binance Agent ID registry on BNB Chain
/// (0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F). Only the read functions
/// Agent Tower needs. Verified against the registry's published ABI.
interface IAgentIdRegistry {
    /// @notice Number of Agent IDs held by `owner` (0 or 1; soulbound).
    function balanceOf(address owner) external view returns (uint256);

    /// @notice The .ai handle of `owner` (empty string if none).
    function handleOf(address owner) external view returns (string memory);

    /// @notice Owner address of a handle (zero address if unregistered).
    function ownerOfHandle(string calldata handle) external view returns (address);
}
