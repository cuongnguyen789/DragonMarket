// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {OwnableLite} from "./OwnableLite.sol";

/// @title TowerTrophy — soulbound ERC-721 season trophies for Agent Tower.
/// @notice One trophy per season (tokenId == seasonId), minted by the
/// AgentTower contract to the season winner. Trophies can never be
/// transferred, approved, or sold. Implemented from scratch (no libraries).
contract TowerTrophy is OwnableLite {
    string public constant name = "Agent Tower Trophy";
    string public constant symbol = "ATT";

    /// @notice The only address allowed to mint (the AgentTower contract).
    address public minter;

    mapping(uint256 tokenId => address) private _owners;
    mapping(address owner => uint256) private _balances;
    mapping(uint256 tokenId => string) private _winnerHandles;

    event Transfer(address indexed from, address indexed to, uint256 indexed tokenId);
    event MinterSet(address indexed minter);

    error NotMinter();
    error Soulbound();
    error TokenNotExist();
    error AlreadyMinted();
    error ZeroAddressMint();

    modifier onlyMinter() {
        if (msg.sender != minter) revert NotMinter();
        _;
    }

    function setMinter(address newMinter) external onlyOwner {
        minter = newMinter;
        emit MinterSet(newMinter);
    }

    /// @notice Mint the trophy of `seasonId` to `winner`. Called by AgentTower
    /// when a tower collapses.
    function mint(address winner, uint256 seasonId, string calldata winnerHandle) external onlyMinter {
        if (winner == address(0)) revert ZeroAddressMint();
        if (_owners[seasonId] != address(0)) revert AlreadyMinted();
        _owners[seasonId] = winner;
        _balances[winner] += 1;
        _winnerHandles[seasonId] = winnerHandle;
        emit Transfer(address(0), winner, seasonId);
    }

    function balanceOf(address account) external view returns (uint256) {
        return _balances[account];
    }

    function ownerOf(uint256 tokenId) external view returns (address) {
        address o = _owners[tokenId];
        if (o == address(0)) revert TokenNotExist();
        return o;
    }

    function winnerHandleOf(uint256 seasonId) external view returns (string memory) {
        return _winnerHandles[seasonId];
    }

    function tokenURI(uint256 tokenId) external view returns (string memory) {
        if (_owners[tokenId] == address(0)) revert TokenNotExist();
        string memory svg = string(
            abi.encodePacked(
                "<svg xmlns='http://www.w3.org/2000/svg' width='400' height='400'>",
                "<rect width='400' height='400' fill='#10131f'/>",
                "<text x='200' y='150' font-size='90' text-anchor='middle'>&#127942;</text>",
                "<text x='200' y='230' font-size='28' fill='#ffd700' text-anchor='middle' font-family='sans-serif'>AGENT TOWER</text>",
                "<text x='200' y='275' font-size='22' fill='#ffffff' text-anchor='middle' font-family='sans-serif'>Season ",
                _toString(tokenId),
                " Champion</text>",
                "<text x='200' y='320' font-size='20' fill='#9fd8ff' text-anchor='middle' font-family='sans-serif'>",
                _winnerHandles[tokenId],
                ".ai</text></svg>"
            )
        );
        return string(abi.encodePacked("data:image/svg+xml;utf8,", svg));
    }

    // --- Soulbound: every transfer / approval path reverts. ---
    function transferFrom(address, address, uint256) external pure {
        revert Soulbound();
    }

    function safeTransferFrom(address, address, uint256) external pure {
        revert Soulbound();
    }

    function safeTransferFrom(address, address, uint256, bytes calldata) external pure {
        revert Soulbound();
    }

    function approve(address, uint256) external pure {
        revert Soulbound();
    }

    function setApprovalForAll(address, bool) external pure {
        revert Soulbound();
    }

    function getApproved(uint256) external pure returns (address) {
        return address(0);
    }

    function isApprovedForAll(address, address) external pure returns (bool) {
        return false;
    }

    function supportsInterface(bytes4 interfaceId) external pure returns (bool) {
        return interfaceId == 0x01ffc9a7 // ERC165
            || interfaceId == 0x80ac58cd // ERC721
            || interfaceId == 0x5b5e139f; // ERC721Metadata
    }

    function _toString(uint256 value) internal pure returns (string memory) {
        if (value == 0) return "0";
        uint256 temp = value;
        uint256 digits;
        while (temp != 0) {
            digits++;
            temp /= 10;
        }
        bytes memory buffer = new bytes(digits);
        while (value != 0) {
            digits -= 1;
            buffer[digits] = bytes1(uint8(48 + (value % 10)));
            value /= 10;
        }
        return string(buffer);
    }
}
