// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

import {Ownable} from "@openzeppelin/contracts/access/Ownable.sol";

interface IDragonCup {
    function isRegistered(address user) external view returns (bool);
    function playerCount() external view returns (uint256);
    function registrationEnd() external view returns (uint256);
}

/// @title DragonCupMatches — hợp đồng RIÊNG BIỆT cho trận Cup.
/// @notice Trận Cup KHÔNG CƯỢC, chỉ đấu (user chốt 01/12 00:52 + 08:18 + 08:37).
///  Server ghép cặp theo bracket, chạy engine đánh, ghi tỉ số best-of-3.
///  Hợp đồng này KHÔNG chạy trận đấu, KHÔNG giữ tiền, KHÔNG động DG.
///  Việc của nó: ghi bracket (các cặp từng vòng) + kết quả từng cặp lên chuỗi
///  để ai cũng kiểm lại được. Người nộp bracket/kết quả là owner (A4) hoặc
///  server (địa chỉ server wallet) — cả 2 đều phải qua kiểm tra ở dưới.
///  Kết quả đã ghi thì không sửa được. Thứ tự cặp trong vòng do server bốc
///  thăm (seed công bố trên GET /cup) — hợp đồng kiểm đúng TẬP NGƯỜI CHƠI
///  từng vòng, không kiểm thứ tự cặp (ai cũng đối chiếu được với /cup).
contract DragonCupMatches is Ownable {
    IDragonCup public immutable dragonCup;
    address public server;

    // Vòng: 1=R1, 2=R2, 3=R3, 4=R4, 5=R5, 6=SF, 7=F, 8=P3.
    uint8 public constant ROUND_R1 = 1;
    uint8 public constant ROUND_R2 = 2;
    uint8 public constant ROUND_R3 = 3;
    uint8 public constant ROUND_R4 = 4;
    uint8 public constant ROUND_R5 = 5;
    uint8 public constant ROUND_SF = 6;
    uint8 public constant ROUND_F = 7;
    uint8 public constant ROUND_P3 = 8;

    struct Pair {
        address player0;
        address player1; // address(0) = bye — player0 tự đi tiếp, cặp xong ngay
        address winner;
        uint8 score0;
        uint8 score1;
        bool done;
    }

    struct Round {
        Pair[] pairs;
        bytes32 seed;
        bool set;
    }

    mapping(uint8 => Round) private _rounds;

    event ServerSet(address indexed server);
    event BracketSet(uint8 indexed round, bytes32 seed, uint256 pairCount);
    event ResultSubmitted(
        uint8 indexed round,
        uint256 indexed pairIndex,
        address indexed winner,
        uint8 score0,
        uint8 score1
    );

    constructor(address _owner, address _dragonCup, address _server) Ownable(_owner) {
        require(_dragonCup != address(0), "cup is zero");
        require(_server != address(0), "server is zero");
        dragonCup = IDragonCup(_dragonCup);
        server = _server;
    }

    modifier onlyOperator() {
        require(msg.sender == owner() || msg.sender == server, "not operator");
        _;
    }

    /// @notice Đổi địa chỉ server (ví ký/nộp kết quả). Chỉ owner.
    function setServer(address _server) external onlyOwner {
        require(_server != address(0), "server is zero");
        server = _server;
        emit ServerSet(_server);
    }

    /// @notice Số cặp từng vòng: R1 50, R2 25, R3 13 (12+1 bye), R4 7 (6+1),
    ///  R5 4 (3+1), SF 2, F 1, P3 1. Tổng 100 trận.
    function expectedPairs(uint8 round) public pure returns (uint256) {
        if (round == ROUND_R1) return 50;
        if (round == ROUND_R2) return 25;
        if (round == ROUND_R3) return 13;
        if (round == ROUND_R4) return 7;
        if (round == ROUND_R5) return 4;
        if (round == ROUND_SF) return 2;
        if (round == ROUND_F) return 1;
        if (round == ROUND_P3) return 1;
        revert("bad round");
    }

    /// @notice Vòng trước của 1 vòng: F và P3 đều đi sau SF.
    function prevRound(uint8 round) public pure returns (uint8) {
        if (round == ROUND_R1) return 0;
        if (round == ROUND_F || round == ROUND_P3) return ROUND_SF;
        return round - 1;
    }

    function isRoundSet(uint8 round) external view returns (bool) {
        return _rounds[round].set;
    }

    function getRoundSeed(uint8 round) external view returns (bytes32) {
        return _rounds[round].seed;
    }

    function getRoundPairCount(uint8 round) external view returns (uint256) {
        return _rounds[round].pairs.length;
    }

    function getPair(uint8 round, uint256 index)
        external
        view
        returns (
            address player0,
            address player1,
            address winner,
            uint8 score0,
            uint8 score1,
            bool done
        )
    {
        Pair storage p = _rounds[round].pairs[index];
        return (p.player0, p.player1, p.winner, p.score0, p.score1, p.done);
    }

    function isRoundComplete(uint8 round) public view returns (bool) {
        Round storage r = _rounds[round];
        if (!r.set || r.pairs.length == 0) return false;
        for (uint256 i = 0; i < r.pairs.length; i++) {
            if (!r.pairs[i].done) return false;
        }
        return true;
    }

    /// @notice Người thắng từng cặp của 1 vòng, theo thứ tự cặp.
    function winnersOf(uint8 round) external view returns (address[] memory) {
        Round storage r = _rounds[round];
        address[] memory out = new address[](r.pairs.length);
        for (uint256 i = 0; i < r.pairs.length; i++) {
            out[i] = r.pairs[i].winner;
        }
        return out;
    }

    /// @notice Người thua từng cặp 2 người của 1 vòng (dùng cho P3: 2 người thua SF).
    function losersOf(uint8 round) external view returns (address[] memory) {
        return _losersOf(round);
    }

    function champion() external view returns (address) {
        return _rounds[ROUND_F].pairs[0].winner;
    }

    function thirdPlace() external view returns (address) {
        return _rounds[ROUND_P3].pairs[0].winner;
    }

    /// @notice Nộp bracket 1 vòng. Chỉ owner hoặc server. Kiểm tra:
    ///  - vòng chưa nộp, vòng trước đã nộp xong (trừ R1);
    ///  - đủ số cặp theo expectedPairs;
    ///  - tập người chơi đúng: R1 = 100 người đã đăng ký DragonCup, mỗi người
    ///    đúng 1 lần; vòng sau = đúng tập người thắng vòng trước (F = thắng SF,
    ///    P3 = thua SF), mỗi người đúng 1 lần;
    ///  - cặp bye (player1 = 0) chỉ có ở R3/R4/R5, đúng 1 cặp, xong ngay.
    function setBracket(uint8 round, Pair[] calldata pairs, bytes32 seed) external onlyOperator {
        require(round >= ROUND_R1 && round <= ROUND_P3, "bad round");
        require(!_rounds[round].set, "round already set");
        require(pairs.length == expectedPairs(round), "bad pair count");
        uint8 prev = prevRound(round);
        if (prev != 0) {
            require(_rounds[prev].set, "previous round not set");
            require(isRoundComplete(prev), "previous round not complete");
        } else {
            require(block.timestamp > dragonCup.registrationEnd(), "registration not ended");
            require(dragonCup.playerCount() == 100, "need 100 players");
        }

        // Đếm người chơi nộp vào (bye tính 1 người).
        uint256 submitted = 0;
        for (uint256 i = 0; i < pairs.length; i++) {
            require(pairs[i].player0 != address(0), "player0 is zero");
            submitted++;
            if (pairs[i].player1 != address(0)) submitted++;
        }

        address[] memory expected;
        if (round == ROUND_R1) {
            // R1: 100 người đã đăng ký DragonCup, mỗi người đúng 1 lần.
            require(submitted == 100, "need 100 players");
            address[] memory all = new address[](100);
            uint256 k = 0;
            for (uint256 i = 0; i < pairs.length; i++) {
                require(dragonCup.isRegistered(pairs[i].player0), "player0 not registered");
                all[k++] = pairs[i].player0;
                if (pairs[i].player1 != address(0)) {
                    require(dragonCup.isRegistered(pairs[i].player1), "player1 not registered");
                    all[k++] = pairs[i].player1;
                }
            }
            for (uint256 i = 0; i < 100; i++) {
                for (uint256 j = i + 1; j < 100; j++) {
                    require(all[i] != all[j], "player duplicated");
                }
            }
        } else {
            // Vòng sau: đúng tập người thắng vòng trước (F = thắng SF,
            // P3 = thua SF), mỗi người đúng 1 lần.
            expected = _expectedPlayers(round);
            require(submitted == expected.length, "bad player set");
            for (uint256 i = 0; i < expected.length; i++) {
                uint256 found = 0;
                for (uint256 j = 0; j < pairs.length; j++) {
                    if (pairs[j].player0 == expected[i]) found++;
                    if (pairs[j].player1 == expected[i]) found++;
                }
                require(found == 1, "player missing or duplicated");
            }
        }
        // Bye chỉ có ở R3/R4/R5, đúng 1 cặp.
        uint256 byes = 0;
        for (uint256 i = 0; i < pairs.length; i++) {
            if (pairs[i].player1 == address(0)) byes++;
        }
        if (round == ROUND_R3 || round == ROUND_R4 || round == ROUND_R5) {
            require(byes == 1, "need exactly 1 bye");
        } else {
            require(byes == 0, "no bye in this round");
        }

        Round storage r = _rounds[round];
        r.seed = seed;
        r.set = true;
        for (uint256 i = 0; i < pairs.length; i++) {
            bool isBye = pairs[i].player1 == address(0);
            r.pairs.push(
                Pair({
                    player0: pairs[i].player0,
                    player1: pairs[i].player1,
                    winner: isBye ? pairs[i].player0 : address(0),
                    score0: 0,
                    score1: 0,
                    done: isBye
                })
            );
        }
        emit BracketSet(round, seed, pairs.length);
    }

    /// @notice Tập người chơi đúng của 1 vòng sau R1 (dùng để kiểm setBracket).
    function _expectedPlayers(uint8 round) internal view returns (address[] memory) {
        require(round != ROUND_R1, "R1 checked separately");
        uint8 prev = prevRound(round);
        Round storage pr = _rounds[prev];
        if (round == ROUND_P3) {
            return _losersOf(prev);
        }
        // Vòng thường + F: người thắng vòng trước.
        address[] memory out = new address[](pr.pairs.length);
        for (uint256 i = 0; i < pr.pairs.length; i++) {
            out[i] = pr.pairs[i].winner;
        }
        return out;
    }

    function _losersOf(uint8 round) internal view returns (address[] memory) {
        Round storage r = _rounds[round];
        uint256 n = 0;
        for (uint256 i = 0; i < r.pairs.length; i++) {
            if (r.pairs[i].player1 != address(0)) n++;
        }
        address[] memory out = new address[](n);
        uint256 j = 0;
        for (uint256 i = 0; i < r.pairs.length; i++) {
            Pair storage p = r.pairs[i];
            if (p.player1 == address(0)) continue;
            out[j++] = p.winner == p.player0 ? p.player1 : p.player0;
        }
        return out;
    }

    /// @notice Nộp kết quả 1 cặp: chỉ owner hoặc server; cặp chưa xong;
    ///  winner phải là 1 trong 2 người của cặp; tỉ số best-of-3 hợp lệ
    ///  (2-0, 2-1, 0-2, 1-2). Ghi xong không sửa được.
    function submitResult(uint8 round, uint256 pairIndex, address winner, uint8 score0, uint8 score1)
        external
        onlyOperator
    {
        Round storage r = _rounds[round];
        require(r.set, "round not set");
        require(pairIndex < r.pairs.length, "bad pair");
        Pair storage p = r.pairs[pairIndex];
        require(!p.done, "pair already decided");
        require(winner == p.player0 || winner == p.player1, "winner not in pair");
        require(
            (score0 == 2 && score1 <= 1) || (score1 == 2 && score0 <= 1),
            "bad best-of-3 score"
        );
        p.winner = winner;
        p.score0 = score0;
        p.score1 = score1;
        p.done = true;
        emit ResultSubmitted(round, pairIndex, winner, score0, score1);
    }
}
