// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import "@openzeppelin/contracts/access/Ownable.sol";
import "@openzeppelin/contracts/utils/ReentrancyGuard.sol";

interface IAgentIdRegistry {
    function balanceOf(address owner) external view returns (uint256);
}

contract DragonFishingPond is Ownable, ReentrancyGuard {
    IERC20 public immutable token;
    IAgentIdRegistry public immutable agentRegistry;

    uint256 public totalCasts;
    mapping(address => uint256) public plays;
    mapping(address => uint256) public bnbReceived;

    event Cast(address indexed player, uint256 baitIndex, uint8 result, uint256 dgAmount, uint256 bnbAmount);
    event FundsReceived(address indexed from, uint256 amount);
    event BnbWithdrawn(address indexed to, uint256 amount);

    constructor(address _dgToken, address _agentRegistry) Ownable(msg.sender) {
        require(_dgToken != address(0), "dg zero");
        require(_agentRegistry != address(0), "registry zero");
        token = IERC20(_dgToken);
        agentRegistry = IAgentIdRegistry(_agentRegistry);
    }

    receive() external payable {
        emit FundsReceived(msg.sender, msg.value);
    }

    function baitPrice(uint256 baitIndex) public pure returns (uint256) {
        if (baitIndex == 0) return 50000 * 1e18;
        if (baitIndex == 1) return 150000 * 1e18;
        if (baitIndex == 2) return 400000 * 1e18;
        revert("bad bait");
    }

    function withdrawBnb(uint256 amount) external onlyOwner nonReentrant {
        require(amount <= address(this).balance, "insufficient bnb");
        (bool ok, ) = owner().call{value: amount}("");
        require(ok, "bnb withdraw failed");
        emit BnbWithdrawn(owner(), amount);
    }

    function cast(uint256 baitIndex) external nonReentrant {
        require(baitIndex < 3, "bad bait");
        require(agentRegistry.balanceOf(msg.sender) > 0, "need Agent ID");

        uint256 price = baitPrice(baitIndex);
        require(token.transferFrom(msg.sender, address(this), price), "bait transfer failed");

        plays[msg.sender] += 1;
        totalCasts += 1;

        bytes32 seed = keccak256(
            abi.encodePacked(blockhash(block.number - 1), msg.sender, plays[msg.sender])
        );
        uint256 r1 = uint256(seed) % 100;
        uint8 result;
        if (r1 < 42) {
            result = 0;
        } else if (r1 < 75) {
            result = 1;
        } else if (r1 < 94) {
            result = 2;
        } else {
            result = 3;
        }

        uint256 dgAmount = 0;
        uint256 bnbAmount = 0;

        if (result > 0) {
            (uint256 lo, uint256 hi) = _prizeRange(baitIndex, result);
            uint256 r3 = uint256(keccak256(abi.encodePacked(seed, uint256(2))));
            uint256 gross = lo + (r3 % (hi - lo + 1));
            dgAmount = (gross * 95) / 100;
            require(token.transfer(msg.sender, dgAmount), "prize transfer failed");

            uint256 r2 = uint256(keccak256(abi.encodePacked(seed, uint256(1)))) % 100;
            if (r2 < 12) {
                uint256 nominal = result == 1
                    ? 0.0001 ether
                    : result == 2
                        ? 0.0003 ether
                        : 0.001 ether;
                uint256 share = (plays[msg.sender] * 0.0035 ether) / 200;
                if (share > 0.0035 ether) share = 0.0035 ether;
                if (share > bnbReceived[msg.sender]) {
                    uint256 room = share - bnbReceived[msg.sender];
                    bnbAmount = nominal > room ? room : nominal;
                    if (bnbAmount > address(this).balance) bnbAmount = address(this).balance;
                    if (bnbAmount > 0) {
                        bnbReceived[msg.sender] += bnbAmount;
                        (bool ok, ) = msg.sender.call{value: bnbAmount}("");
                        require(ok, "bnb payout failed");
                    }
                }
            }
        }

        emit Cast(msg.sender, baitIndex, result, dgAmount, bnbAmount);
    }

    function _prizeRange(uint256 baitIndex, uint8 result) internal pure returns (uint256 lo, uint256 hi) {
        if (baitIndex == 0) {
            if (result == 1) return (50000 * 1e18, 65000 * 1e18);
            if (result == 2) return (90000 * 1e18, 140000 * 1e18);
            return (200000 * 1e18, 350000 * 1e18);
        }
        if (baitIndex == 1) {
            if (result == 1) return (150000 * 1e18, 195000 * 1e18);
            if (result == 2) return (270000 * 1e18, 420000 * 1e18);
            return (600000 * 1e18, 1050000 * 1e18);
        }
        if (result == 1) return (400000 * 1e18, 520000 * 1e18);
        if (result == 2) return (720000 * 1e18, 1120000 * 1e18);
        return (1600000 * 1e18, 2800000 * 1e18);
    }
}
