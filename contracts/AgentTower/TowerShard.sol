// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {OwnableLite} from "./OwnableLite.sol";

interface IERC1155Receiver {
    function onERC1155Received(address operator, address from, uint256 id, uint256 value, bytes calldata data)
        external
        returns (bytes4);

    function onERC1155BatchReceived(
        address operator,
        address from,
        uint256[] calldata ids,
        uint256[] calldata values,
        bytes calldata data
    ) external returns (bytes4);
}

/// @title TowerShard — ERC-1155 tower shards for Agent Tower.
/// @notice Token id == seasonId. Every agent who placed a block in a season
/// can claim one shard of that season after the tower falls. Shards are
/// transferable collectibles. Implemented from scratch (no libraries).
contract TowerShard is OwnableLite {
    /// @notice The only address allowed to mint (the AgentTower contract).
    address public minter;

    mapping(uint256 id => mapping(address account => uint256)) private _balances;
    mapping(address account => mapping(address operator => bool)) private _approvals;

    event TransferSingle(
        address indexed operator, address indexed from, address indexed to, uint256 id, uint256 value
    );
    event TransferBatch(
        address indexed operator, address indexed from, address indexed to, uint256[] ids, uint256[] values
    );
    event ApprovalForAll(address indexed account, address indexed operator, bool approved);
    event MinterSet(address indexed minter);

    error NotMinter();
    error NotApproved();
    error InsufficientBalance();
    error ZeroAddressTransfer();
    error LengthMismatch();
    error ReceiverRejected();

    modifier onlyMinter() {
        if (msg.sender != minter) revert NotMinter();
        _;
    }

    function setMinter(address newMinter) external onlyOwner {
        minter = newMinter;
        emit MinterSet(newMinter);
    }

    function mint(address to, uint256 seasonId, uint256 amount) external onlyMinter {
        if (to == address(0)) revert ZeroAddressTransfer();
        _balances[seasonId][to] += amount;
        emit TransferSingle(msg.sender, address(0), to, seasonId, amount);
        _checkReceiver(msg.sender, address(0), to, seasonId, amount, "");
    }

    function balanceOf(address account, uint256 id) external view returns (uint256) {
        return _balances[id][account];
    }

    function balanceOfBatch(address[] calldata accounts, uint256[] calldata ids)
        external
        view
        returns (uint256[] memory)
    {
        if (accounts.length != ids.length) revert LengthMismatch();
        uint256[] memory result = new uint256[](accounts.length);
        for (uint256 i = 0; i < accounts.length; i++) {
            result[i] = _balances[ids[i]][accounts[i]];
        }
        return result;
    }

    function setApprovalForAll(address operator, bool approved) external {
        _approvals[msg.sender][operator] = approved;
        emit ApprovalForAll(msg.sender, operator, approved);
    }

    function isApprovedForAll(address account, address operator) external view returns (bool) {
        return _approvals[account][operator];
    }

    function safeTransferFrom(address from, address to, uint256 id, uint256 value, bytes calldata data) external {
        if (msg.sender != from && !_approvals[from][msg.sender]) revert NotApproved();
        if (to == address(0)) revert ZeroAddressTransfer();
        uint256 bal = _balances[id][from];
        if (bal < value) revert InsufficientBalance();
        _balances[id][from] = bal - value;
        _balances[id][to] += value;
        emit TransferSingle(msg.sender, from, to, id, value);
        _checkReceiver(msg.sender, from, to, id, value, data);
    }

    function safeBatchTransferFrom(
        address from,
        address to,
        uint256[] calldata ids,
        uint256[] calldata values,
        bytes calldata data
    ) external {
        if (msg.sender != from && !_approvals[from][msg.sender]) revert NotApproved();
        if (to == address(0)) revert ZeroAddressTransfer();
        if (ids.length != values.length) revert LengthMismatch();
        for (uint256 i = 0; i < ids.length; i++) {
            uint256 bal = _balances[ids[i]][from];
            if (bal < values[i]) revert InsufficientBalance();
            _balances[ids[i]][from] = bal - values[i];
            _balances[ids[i]][to] += values[i];
        }
        emit TransferBatch(msg.sender, from, to, ids, values);
        if (to.code.length > 0) {
            bytes4 res = IERC1155Receiver(to).onERC1155BatchReceived(msg.sender, from, ids, values, data);
            if (res != IERC1155Receiver.onERC1155BatchReceived.selector) revert ReceiverRejected();
        }
    }

    function uri(uint256 id) external pure returns (string memory) {
        string memory svg = string(
            abi.encodePacked(
                "<svg xmlns='http://www.w3.org/2000/svg' width='400' height='400'>",
                "<rect width='400' height='400' fill='#10131f'/>",
                "<text x='200' y='170' font-size='80' text-anchor='middle'>&#129513;</text>",
                "<text x='200' y='250' font-size='26' fill='#ffd700' text-anchor='middle' font-family='sans-serif'>TOWER SHARD</text>",
                "<text x='200' y='295' font-size='20' fill='#ffffff' text-anchor='middle' font-family='sans-serif'>Season ",
                _toString(id),
                "</text></svg>"
            )
        );
        return string(abi.encodePacked("data:image/svg+xml;utf8,", svg));
    }

    function supportsInterface(bytes4 interfaceId) external pure returns (bool) {
        return interfaceId == 0x01ffc9a7 // ERC165
            || interfaceId == 0xd9b67a26 // ERC1155
            || interfaceId == 0x0e89341c; // ERC1155MetadataURI
    }

    function _checkReceiver(address operator, address from, address to, uint256 id, uint256 value, bytes memory data)
        internal
    {
        if (to.code.length > 0) {
            bytes4 res = IERC1155Receiver(to).onERC1155Received(operator, from, id, value, data);
            if (res != IERC1155Receiver.onERC1155Received.selector) revert ReceiverRejected();
        }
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
