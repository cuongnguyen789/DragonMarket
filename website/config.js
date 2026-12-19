/* DRAGON (BSC). Site config.
 * All contracts are deployed and verified on BSC (56). DEPLOYED = true:
 * the site is live. Stats read on-chain; buy / claim are enabled.
 * Wave 3 is the current mint (opens 20 Dec 2026 02:00 UTC).
 */
const CONFIG = {
  // ---- chain ----
  CHAIN_ID: 56,
  CHAIN_ID_HEX: "0x38",
  CHAIN_NAME: "BNB Smart Chain",
  RPC_URLS: ["https://bsc-dataseed1.bnbchain.org", "https://bsc-dataseed2.bnbchain.org", "https://bsc-dataseed3.bnbchain.org", "https://bsc-dataseed4.bnbchain.org", "https://bsc-rpc.publicnode.com"],
  EXPLORER: "https://bscscan.com",

  // ---- contracts (all deployed and verified on BSC) ----
  NFT: "0xfC191B76041498B14dCAE3c802Af3389C74263e6",
  NFT_WAVE2: "0x54920CE121F9398E2e52efE3C6c2C114348D6608", // Wave 2. Deployed 27 Nov 2026, Sourcify exact_match
  BABY: "0xFeF0fBeb7C815Fc5C735FBFFb09B9789172bc138", // BabyDragon. Hatched from eggs, also listed on the same market
  TOKEN: "0x28BeC6903a7b956b9789ca6C20377B4e169C0ee8",
  CLAIM: "0x9327120b8777cD4aCB1d17e98119f56ffba4a429",
  NFT_WAVE3: "0x189904b4C88048a47b43Bc085FB7d25dFbC4c25E", // Wave 3, Sourcify exact_match
  CLAIM_WAVE3_CROWN: "0xfB4256281A2bcf3714A7389c6d4ECfd68a50807D", // Wave 3 CROWN claim, Sourcify exact_match
  CROWN: "0xd28A63E0e3c8CCFFf76Fcc74fC074933fa35929B",
  CLAIM_WAVE2: "0xC17C7Fe3DFc84Cee6F76B55EB5324f573adDE916", // Wave 2 claim (80,000 DG/NFT). Deployed 27 Nov 2026, Sourcify exact_match
  LOCK: "0xb227BcdF7e4B7b3D6686D1bf00a23D0BC74BbA5a",
  MARKET: "0x035E3BdF5656C6F3AF890f8243A5aa684cc99125", // DragonMarketV2. ONE market for Wave 1 + Wave 2 (deployed 28 Nov 2026, Sourcify exact_match). Replaces Market V1 0xF45E54... (7 V1 listings stay on V1 until re-listed here).
  ARENA: "0x763040B78FDCDa6607fa3f2cd60AD38cb48d2F04", // DragonArena. Deployed 28 Nov 2026, Sourcify exact_match + BscScan verified
  CUP: "0x114724f55a3BD4f4E1b36C8B3ad5D92B7B5744c6", // DragonCup. Deployed 01 Dec 2026, Sourcify exact_match
  CUP_MATCHES: "0x41c8ec44aa8bCeDECf0C7f6172Ac071B4b3EFaeb", // DragonCupMatches. Bracket + results registry, deployed 01 Dec 2026, Sourcify exact_match
  ARENA_WS: "wss://dragon-arena-server.onrender.com", // matchmaking server (Render, live mode)
  ARENA_HTTP: "https://dragon-arena-server.onrender.com",
  SERVER_WALLET: "0x339cDA35D34454509F931242b6A69cAd7731268F", // server wallet. Signs match results only, holds no funds
  PAIR: "0xe6cf0841aa5e87bd98795f14b4bb20fe39040fd3", // DG/BNB PancakeSwap V2 pair (opened 500,000 DG + 0.00085 BNB)
  POOL_OPENED: "2026-11-17T13:50:00+07:00",
  OWNER: "0x9cBbb6f70bB1Bea76234690F1226bE022d9182A4",
  MULTICALL3: "0xcA11bde05977b3631167028862bE2a173976CA11",

  // ---- art / metadata hosting ----
  // Images split across 4 Surge domains (Surge rejects a single >~500MB project).
  // Chunk by token ID: 1–1000 → -1, 1001–2000 → -2, 2001–3000 → -3, 3001–4000 → -4.
  IMAGE_BASES: [
    "https://dragon-images-1.surge.sh/images/",
    "https://dragon-images-2.surge.sh/images/",
    "https://dragon-images-3.surge.sh/images/",
    "https://dragon-images-4.surge.sh/images/",
  ],
  META_BASE: "https://dragon-bsc.surge.sh/metadata/",

  // ---- project constants (match the BSC contracts) ----
  TOTAL_SUPPLY: 4000,
  FREE_SUPPLY: 1000,
  MAX_PER_WALLET: 2,
  PAID_PRICE_BNB: "0.001",
  MINT_HOURS: 36,
  CLAIM_PER_NFT: "100000",
  CLAIM_FEE_BNB: "0.00001",
  CLAIM_DAYS: 180,
  CLAIM_POOL_DG: "400000000",
  LOCKED_DG: "200000000",
  LOCK_MONTHS: 6,
  MARKET_FEE_BPS: 500, // 5%
  MIN_PRICE_BNB: "0.0001",

  // ---- wave 2 constants (match DragonWave2 0x54920CE1...D6608) ----
  WAVE2_TOTAL: 2995, // tokenIds 1006-4000
  WAVE2_FREE: 900,
  WAVE2_MAX_PAID: 5, // paid mints per wallet
  WAVE2_CLAIM_PER_NFT: "80000", // $DG per Wave 2 Dragon (claim contract deployed 27 Nov 2026)
  WAVE3_TOTAL: 500, WAVE3_FREE: 100, WAVE3_PAID: 400, WAVE3_PRICE_BNB: "0.002", WAVE3_MAX_PAID: 3, WAVE3_CLAIM_CROWN: "10000",

  // ---- launch state ----
  DEPLOYED: true, // live: all contract addresses above are deployed
};

const NFT_ABI = [
  "function balanceOf(address) view returns (uint256)",
  "function ownerOf(uint256) view returns (address)",
  "function getApproved(uint256) view returns (address)",
  "function approve(address,uint256)",
  "function tokenURI(uint256) view returns (string)",
  "function totalMinted() view returns (uint256)",
  "function freeMinted() view returns (uint256)",
  "function paidMinted() view returns (uint256)",
  "function freeRemaining() view returns (uint256)",
  "function paidRemaining() view returns (uint256)",
  "function mintStart() view returns (uint256)",
  "function mintEnd() view returns (uint256)",
  "function mintEnded() view returns (bool)",
  "function mintedBy(address) view returns (uint256)",
  "function hasClaimedFree(address) view returns (bool)",
  "function freeMint()",
  "function paidMint(uint256 qty) payable",
  "function name() view returns (string)",
  "function symbol() view returns (string)",
];
const NFT_WAVE2_ABI = [
  "function balanceOf(address) view returns (uint256)",
  "function ownerOf(uint256) view returns (address)",
  "function tokenURI(uint256) view returns (string)",
  "function totalMinted() view returns (uint256)",
  "function freeMinted() view returns (uint256)",
  "function freeMintedBy(address) view returns (uint256)",
  "function paidMintedBy(address) view returns (uint256)",
  "function mintedWave1(address) view returns (uint256)",
  "function mintEnded() view returns (bool)",
  "function paused() view returns (bool)",
  "function FREE_SUPPLY() view returns (uint256)",
  "function MAX_SUPPLY() view returns (uint256)",
  "function MAX_PAID_PER_WALLET() view returns (uint256)",
  "function PAID_PRICE() view returns (uint256)",
  "function freeMint()",
  "function paidMint(uint256 qty) payable",
  "function name() view returns (string)",
  "function symbol() view returns (string)",
];

const NFT_WAVE3_ABI = [
  "function balanceOf(address) view returns (uint256)",
  "function ownerOf(uint256) view returns (address)",
  "function tokenURI(uint256) view returns (string)",
  "function totalMinted() view returns (uint256)",
  "function freeMinted() view returns (uint256)",
  "function paidMinted() view returns (uint256)",
  "function freeMintedBy(address) view returns (uint256)",
  "function paidMintedBy(address) view returns (uint256)",
  "function MINT_OPEN() view returns (uint256)",
  "function MINT_CLOSE() view returns (uint256)",
  "function freeMint()",
  "function paidMint(uint256 qty) payable",
  "function name() view returns (string)",
  "function symbol() view returns (string)",
];
const TOKEN_ABI = [
  "function balanceOf(address) view returns (uint256)",
  "function decimals() view returns (uint256)",
  "function name() view returns (string)",
  "function symbol() view returns (string)",
  "function totalSupply() view returns (uint256)",
  "function approve(address,uint256) returns (bool)",
  "function allowance(address,address) view returns (uint256)",
];
const ARENA_ABI = [
  "function joinQueue(uint8 mode, uint256 wager, bytes32 seed) returns (uint256 queueId)",
  "function settle(uint256 matchId, uint256[] queueIds, address[] winners, bool isDraw, bytes signature)",
  "function cancelQueue(uint256 queueId)",
  "function queue(uint256) view returns (address player, uint8 mode, uint256 wager, bytes32 seed, uint256 queuedAt, uint8 status)",
  "function queueCounter() view returns (uint256)",
  "function server() view returns (address)",
  "function pool() view returns (address)",
  "function requireAgentId() view returns (bool)",
  "function requireNFT() view returns (bool)",
  "function wagerTiers(uint256) view returns (uint256)",
  "event PlayerQueued(uint256 indexed queueId, address indexed player, uint8 mode, uint256 wager, bytes32 seed)",
  "event MatchSettled(uint256 indexed matchId, address[] winners, uint256 prizeEach, uint256 poolFee, bool isDraw)",
  "event QueueCancelled(uint256 indexed queueId, address indexed player, uint256 wager)",
];
const CUP_ABI = [
  "function register() payable",
  "function playerCount() view returns (uint256)",
  "function players(uint256) view returns (address)",
  "function registrationStart() view returns (uint256)",
  "function registrationEnd() view returns (uint256)",
  "function registrationOpen() view returns (bool)",
  "function cancelled() view returns (bool)",
  "function isRegistered(address) view returns (bool)",
  "function ENTRY_FEE() view returns (uint256)",
  "function MAX_PLAYERS() view returns (uint256)",
];
const CLAIM_ABI = [
  "function claim() payable",
  "function claimable(address) view returns (uint256)",
  "function claimed(address) view returns (uint256)",
  "function AMOUNT_PER_NFT() view returns (uint256)",
  "function CLAIM_FEE() view returns (uint256)",
  "function START_TIME() view returns (uint256)",
  "function CLAIM_DEADLINE() view returns (uint256)",
  "function token() view returns (address)",
  "function nft() view returns (address)",
];
const CLAIM_WAVE2_ABI = [
  "function claim(uint256 tokenId) payable",
  "function claimable(uint256 tokenId) view returns (uint256)",
  "function hasClaimed(uint256 tokenId) view returns (bool)",
  "function claimed(uint256 tokenId) view returns (bool)",
  "function AMOUNT_PER_NFT() view returns (uint256)",
  "function CLAIM_FEE() view returns (uint256)",
  "function CLAIM_DEADLINE() view returns (uint256)",
  "function token() view returns (address)",
  "function nft() view returns (address)",
];
const LOCK_ABI = [
  "function release()",
  "function releaseTime() view returns (uint256)",
  "function beneficiary() view returns (address)",
  "function token() view returns (address)",
];
const MKT_ABI = [
  // DragonMarketV2 (unified market): every fn takes the NFT contract first.
  // No tradingOpen(). Trading is always open. No LISTING_FEE value (0).
  "function getListing(address,uint256) view returns (address seller, uint256 price, bool active)",
  "function allowedNft(address) view returns (bool)",
  "function ROYALTY_BPS() view returns (uint256)",
  "function MIN_PRICE() view returns (uint256)",
  "function LISTING_FEE() view returns (uint256)",
  "function list(address,uint256,uint256) payable",
  "function buy(address,uint256) payable",
  "function cancel(address,uint256)",
  "function setPrice(address,uint256,uint256)",
];
const MC_ABI = [
  "function aggregate(tuple(address target, bytes callData)[] calls) view returns (uint256 blockNumber, bytes[] returnData)",
];
const PAIR_ABI = [
  "function getReserves() view returns (uint112 reserve0, uint112 reserve1, uint32 blockTimestampLast)",
  "function token0() view returns (address)",
  "function token1() view returns (address)",
];
