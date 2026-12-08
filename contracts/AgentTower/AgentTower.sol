// SPDX-License-Identifier: MIT
pragma solidity ^0.8.26;

import {OwnableLite} from "./OwnableLite.sol";
import {IAgentIdRegistry} from "./IAgentIdRegistry.sol";
import {TowerTrophy} from "./TowerTrophy.sol";
import {TowerShard} from "./TowerShard.sol";

/// @title AgentTower — a shared tower built by Binance Agent ID holders.
/// @notice Every Agent ID may place one block per UTC day on a shared tower.
/// The block carries the placer's .ai handle. The taller the tower, the
/// higher the chance it collapses on the next placement. The agent who
/// placed the last block before the collapse wins the season and receives a
/// soulbound trophy; every participant of the season can claim a shard.
/// A daily golden hour is fixed at the first placement of the day, derived
/// from the hash of the block mined just before it — nobody can know it in
/// advance, and anyone can verify it afterwards. Blocks placed in the
/// golden hour are worth 5 points instead of 1.
/// A season ends when the tower collapses, or after 7 days without a
/// collapse — then the season leader (most season points) wins the trophy.
/// The game is free: placeBlock accepts no value, there are no fees, no
/// withdrawals, no pause and no blacklist. The owner can only tune the
/// collapse curve inside hard-coded bounds.
contract AgentTower is OwnableLite {
    struct Block {
        address placer;
        string handle;
        uint64 placedAt;
        bool golden;
    }

    struct SeasonResult {
        address winner;
        string winnerHandle;
        address collapser;
        string collapserHandle;
        uint256 finalHeight;
        uint64 endedAt;
        bool timedOut;
    }

    IAgentIdRegistry public immutable registry;
    TowerTrophy public immutable trophy;
    TowerShard public immutable shard;

    uint256 public seasonId = 1;
    uint256 public totalBlocks;
    uint256 public tallestTower;

    // Collapse curve (basis points). Owner-tunable inside hard bounds.
    uint256 public baseBps = 50; // 0.50% at height 0
    uint256 public stepBps = 30; // +0.30% per block of height
    uint256 public maxBps = 2500; // 25% cap

    uint256 public constant MIN_BASE_BPS = 10;
    uint256 public constant MAX_BASE_BPS = 500;
    uint256 public constant MIN_STEP_BPS = 1;
    uint256 public constant MAX_STEP_BPS = 200;
    uint256 public constant MIN_MAX_BPS = 500;
    uint256 public constant MAX_MAX_BPS = 5000;

    uint256 public constant GOLDEN_POINTS = 5;
    uint256 public constant NORMAL_POINTS = 1;

    /// @notice A season ends by timeout if it lasts this long without collapsing.
    uint256 public constant SEASON_MAX_DURATION = 7 days;

    Block[] private _blocks;

    mapping(address agent => uint256 dayIndex) public lastPlacedDay;
    mapping(uint256 season => mapping(address agent => uint256)) public pointsSeason;
    mapping(address agent => uint256) public pointsTotal;
    mapping(address agent => uint256) public blocksPlacedBy;
    mapping(address agent => bool) public isPlayer;
    address[] public players;

    mapping(uint256 season => mapping(address agent => bool)) public placedInSeason;
    mapping(uint256 season => mapping(address agent => bool)) public shardClaimed;
    mapping(uint256 season => SeasonResult) private _seasonResults;

    // Golden hour of a day: fixed at the first placement of that day,
    // derived from the hash of the block mined just before it.
    mapping(uint256 day => uint256) public goldenHourOfDay;
    mapping(uint256 day => bool) public goldenHourSet;

    // Season timing + leader (for the timeout ending).
    uint256 public seasonStartedAt;
    address public seasonLeader;
    uint256 public seasonLeaderPoints;

    event BlockPlaced(
        uint256 indexed seasonId, uint256 height, address indexed placer, string handle, bool golden, uint256 points
    );
    event TowerCollapsed(
        uint256 indexed seasonId, address indexed winner, address indexed collapser, uint256 finalHeight
    );
    event SeasonTimedOut(uint256 indexed seasonId, address indexed winner, uint256 finalHeight);
    event SeasonStarted(uint256 indexed seasonId);
    event ShardClaimed(uint256 indexed seasonId, address indexed agent);
    event ParamsUpdated(uint256 baseBps, uint256 stepBps, uint256 maxBps);

    error NoAgentId();
    error AlreadyPlacedToday();
    error SeasonNotEnded();
    error NotInSeason();
    error ShardAlreadyClaimed();
    error ParamsOutOfBounds();
    error SeasonNotTimedOut();

    constructor(address registry_, address trophy_, address shard_) {
        registry = IAgentIdRegistry(registry_);
        trophy = TowerTrophy(trophy_);
        shard = TowerShard(shard_);
        seasonStartedAt = block.timestamp;
        emit SeasonStarted(1);
    }

    // ------------------------------------------------------------------
    // Game views
    // ------------------------------------------------------------------

    function height() public view returns (uint256) {
        return _blocks.length;
    }

    function playerCount() external view returns (uint256) {
        return players.length;
    }

    /// @notice Collapse chance (bps) for the next placement at height `h`.
    function collapseChanceBps(uint256 h) public view returns (uint256) {
        uint256 chance = baseBps + h * stepBps;
        return chance > maxBps ? maxBps : chance;
    }

    /// @notice The golden hour (0-23 UTC) of a day, once fixed by the first
    /// placement of that day. Returns 0 if not fixed yet — check
    /// goldenHourSet(day) first. Before the first placement, nobody can
    /// know it: it depends on the hash of a block not mined yet.
    function goldenHour(uint256 dayIndex) public view returns (uint256) {
        return goldenHourOfDay[dayIndex];
    }

    function currentDay() public view returns (uint256) {
        return block.timestamp / 86400;
    }

    function currentHourUtc() public view returns (uint256) {
        return (block.timestamp / 3600) % 24;
    }

    function isGoldenNow() public view returns (bool) {
        uint256 day = currentDay();
        if (!goldenHourSet[day]) return false;
        return currentHourUtc() == goldenHourOfDay[day];
    }

    function canPlace(address agent) external view returns (bool) {
        return registry.balanceOf(agent) > 0 && lastPlacedDay[agent] != currentDay();
    }

    /// @notice Timestamp at which the current season times out.
    function seasonEndsAt() external view returns (uint256) {
        return seasonStartedAt + SEASON_MAX_DURATION;
    }

    /// @notice True when the current season has lasted 7 days without
    /// collapsing and the tower is not empty.
    function seasonTimedOut() public view returns (bool) {
        return _blocks.length > 0 && block.timestamp >= seasonStartedAt + SEASON_MAX_DURATION;
    }

    function getBlocks() external view returns (Block[] memory) {
        return _blocks;
    }

    function getSeasonResult(uint256 season) external view returns (SeasonResult memory) {
        return _seasonResults[season];
    }

    function getPlayers(uint256 offset, uint256 limit) external view returns (address[] memory result) {
        uint256 total = players.length;
        if (offset >= total) return new address[](0);
        uint256 end = offset + limit;
        if (end > total) end = total;
        result = new address[](end - offset);
        for (uint256 i = offset; i < end; i++) {
            result[i - offset] = players[i];
        }
    }

    // ------------------------------------------------------------------
    // Game actions
    // ------------------------------------------------------------------

    /// @notice Place today's block. Free: only gas. Reverts if the caller
    /// holds no Agent ID or already placed today. If the current season
    /// has timed out, it ends first and this block starts the new season.
    function placeBlock() external {
        if (registry.balanceOf(msg.sender) == 0) revert NoAgentId();
        uint256 day = currentDay();
        if (lastPlacedDay[msg.sender] == day) revert AlreadyPlacedToday();
        if (seasonTimedOut()) {
            _endSeason(seasonLeader, _handleOf(seasonLeader), address(0), "", true);
        }
        lastPlacedDay[msg.sender] = day;

        // Fix today's golden hour at the first placement of the day.
        if (!goldenHourSet[day]) {
            goldenHourOfDay[day] = uint256(keccak256(abi.encodePacked(blockhash(block.number - 1), day))) % 24;
            goldenHourSet[day] = true;
        }

        string memory handle = registry.handleOf(msg.sender);
        bool golden = isGoldenNow();
        uint256 pts = golden ? GOLDEN_POINTS : NORMAL_POINTS;

        uint256 h = _blocks.length;
        address previousPlacer = h > 0 ? _blocks[h - 1].placer : address(0);
        string memory previousHandle = h > 0 ? _blocks[h - 1].handle : "";
        // An empty tower restarts the season clock on its first block, so a
        // season that sat empty for 7+ days does not time out instantly.
        if (h == 0) seasonStartedAt = block.timestamp;

        _blocks.push(Block({placer: msg.sender, handle: handle, placedAt: uint64(block.timestamp), golden: golden}));
        totalBlocks += 1;
        pointsSeason[seasonId][msg.sender] += pts;
        pointsTotal[msg.sender] += pts;
        blocksPlacedBy[msg.sender] += 1;
        placedInSeason[seasonId][msg.sender] = true;
        if (pointsSeason[seasonId][msg.sender] > seasonLeaderPoints) {
            seasonLeader = msg.sender;
            seasonLeaderPoints = pointsSeason[seasonId][msg.sender];
        }
        if (!isPlayer[msg.sender]) {
            isPlayer[msg.sender] = true;
            players.push(msg.sender);
        }

        emit BlockPlaced(seasonId, h + 1, msg.sender, handle, golden, pts);

        // The first block of a season can never collapse the tower.
        if (h == 0) return;

        uint256 roll = uint256(
            keccak256(abi.encodePacked(blockhash(block.number - 1), block.timestamp, msg.sender, totalBlocks))
        ) % 10000;
        if (roll < collapseChanceBps(h)) {
            _endSeason(previousPlacer, previousHandle, msg.sender, handle, false);
        }
    }

    /// @notice End a season that lasted 7 days without collapsing. Anyone
    /// may call it; the season leader wins the trophy.
    function endSeasonByTimeout() external {
        if (!seasonTimedOut()) revert SeasonNotTimedOut();
        _endSeason(seasonLeader, _handleOf(seasonLeader), address(0), "", true);
    }

    /// @notice Claim the shard of an ended season you took part in.
    function claimShard(uint256 season) external {
        if (season >= seasonId) revert SeasonNotEnded();
        if (!placedInSeason[season][msg.sender]) revert NotInSeason();
        if (shardClaimed[season][msg.sender]) revert ShardAlreadyClaimed();
        shardClaimed[season][msg.sender] = true;
        shard.mint(msg.sender, season, 1);
        emit ShardClaimed(season, msg.sender);
    }

    // ------------------------------------------------------------------
    // Owner: tune the collapse curve inside hard bounds only.
    // ------------------------------------------------------------------

    function setParams(uint256 newBaseBps, uint256 newStepBps, uint256 newMaxBps) external onlyOwner {
        if (newBaseBps < MIN_BASE_BPS || newBaseBps > MAX_BASE_BPS) revert ParamsOutOfBounds();
        if (newStepBps < MIN_STEP_BPS || newStepBps > MAX_STEP_BPS) revert ParamsOutOfBounds();
        if (newMaxBps < MIN_MAX_BPS || newMaxBps > MAX_MAX_BPS) revert ParamsOutOfBounds();
        baseBps = newBaseBps;
        stepBps = newStepBps;
        maxBps = newMaxBps;
        emit ParamsUpdated(newBaseBps, newStepBps, newMaxBps);
    }

    // ------------------------------------------------------------------
    // Internal
    // ------------------------------------------------------------------

    function _handleOf(address agent) internal view returns (string memory) {
        return agent == address(0) ? "" : registry.handleOf(agent);
    }

    /// @notice End the current season. `timedOut` true means the 7-day
    /// limit hit: winner is the season leader, collapser is the zero address.
    /// Otherwise the winner is the placer before the collapser.
    function _endSeason(
        address winner,
        string memory winnerHandle,
        address collapser,
        string memory collapserHandle,
        bool timedOut
    ) internal {
        uint256 finalHeight = _blocks.length;
        if (finalHeight > tallestTower) tallestTower = finalHeight;

        _seasonResults[seasonId] = SeasonResult({
            winner: winner,
            winnerHandle: winnerHandle,
            collapser: collapser,
            collapserHandle: collapserHandle,
            finalHeight: finalHeight,
            endedAt: uint64(block.timestamp),
            timedOut: timedOut
        });

        if (winner != address(0)) {
            trophy.mint(winner, seasonId, winnerHandle);
        }
        if (timedOut) {
            emit SeasonTimedOut(seasonId, winner, finalHeight);
        } else {
            emit TowerCollapsed(seasonId, winner, collapser, finalHeight);
        }

        delete _blocks;
        seasonId += 1;
        seasonStartedAt = block.timestamp;
        seasonLeader = address(0);
        seasonLeaderPoints = 0;
        emit SeasonStarted(seasonId);
    }
}
