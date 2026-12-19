// Deploy Dragon Wave 3 + DragonWave3CrownClaim to BSC mainnet (chain 56).
// Mint opens 09:00 20/12/2026 Asia/Ho_Chi_Minh (hardcoded MINT_OPEN in contract),
// so deploying the evening before is safe: freeMint/paidMint revert before then.
//
// Usage (key ONLY via env, never stored, never printed):
//   ESTIMATE_ONLY=1 node scripts/deploy-wave3.js
//   DKEY=<private key of wallet tail 13> node scripts/deploy-wave3.js
//
// Steps: compile solc 0.8.28 optimizer 200 (save standard JSON used at deploy,
// unique filename, never overwrite) -> deploy Wave3 -> read back on-chain ->
// deploy Claim -> read back -> transfer exactly 5,000,000 CROWN to Claim ->
// read back -> write deployed-wave3.json (no key). Sourcify/BscScan verify is
// a separate step using the saved standard JSON files.
const fs = require("fs");
const path = require("path");
const solc = require("solc");
const { ethers } = require("ethers");

const ROOT = path.join(__dirname, "..");
const RPC_URLS = [
  "https://bsc-dataseed.binance.org",
  "https://bsc-rpc.publicnode.com",
  "https://bsc-dataseed1.bnbchain.org",
];
const DEPLOYER = "0xdE0b742753E3A2bfE7a7D2F247eF1ab2515dae13"; // wallet tail 13
const REGISTRY = "0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F";
const CROWN = "0xd28A63E0e3c8CCFFf76Fcc74fC074933fa35929B";
const WBNB = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c";
const BASE_URI = "https://dragon-bsc.surge.sh/metadata/";
const CLAIM_FUND = 5000000n * 10n ** 18n; // 5,000,000 CROWN
const GAS_PRICE = 50000000n; // 0.05 gwei

function findImports(importPath) {
  const candidates = [
    path.join(ROOT, "node_modules", importPath),
    path.join(ROOT, importPath),
    path.join(ROOT, "contracts", importPath),
  ];
  for (const p of candidates) {
    if (fs.existsSync(p)) return { contents: fs.readFileSync(p, "utf8") };
  }
  return { error: "File not found: " + importPath };
}

function compileOne(fileName, contractName) {
  const sourcePath = path.join(ROOT, "contracts", fileName);
  const input = {
    language: "Solidity",
    sources: { [fileName]: { content: fs.readFileSync(sourcePath, "utf8") } },
    settings: {
      optimizer: { enabled: true, runs: 200 },
      outputSelection: { "*": { "*": ["abi", "evm.bytecode.object"] } },
    },
  };
  const output = JSON.parse(
    solc.compile(JSON.stringify(input), { import: findImports })
  );
  const errors = (output.errors || []).filter((e) => e.severity === "error");
  if (errors.length) {
    throw new Error("Compile " + fileName + ": " + errors.map((e) => e.formattedMessage).join("\n"));
  }
  const c = output.contracts[fileName][contractName];
  if (!c) throw new Error("Contract not found in output: " + contractName);
  // Save the exact standard JSON used for this deploy (unique name, no overwrite).
  const stamp = new Date().toISOString().replace(/[:.]/g, "-");
  const stdPath = path.join(ROOT, `standard_wave3_${contractName}_${stamp}.json`);
  fs.writeFileSync(stdPath, JSON.stringify(input, null, 2));
  console.log("Compiled", contractName, "| bytecode bytes:", (c.evm.bytecode.object.length - 2) / 2, "| standard JSON:", path.basename(stdPath));
  return { abi: c.abi, bytecode: "0x" + c.evm.bytecode.object, standardJson: path.basename(stdPath) };
}

async function connectProvider() {
  for (const url of RPC_URLS) {
    try {
      const provider = new ethers.JsonRpcProvider(url, 56);
      const n = await provider.getNetwork();
      if (n.chainId === 56n) { console.log("RPC OK:", url); return provider; }
    } catch (e) { console.log("RPC loi:", url, "-", e.message); }
  }
  throw new Error("Khong ket noi duoc BSC RPC");
}

async function main() {
  const estimateOnly = process.env.ESTIMATE_ONLY === "1";
  const provider = await connectProvider();

  const wave3Art = compileOne("DragonWave3.sol", "DragonWave3");
  const claimArt = compileOne("DragonWave3CrownClaim.sol", "DragonWave3CrownClaim");

  let wallet = null;
  let from = DEPLOYER;
  if (!estimateOnly) {
    const key = process.env.DKEY;
    if (!key) throw new Error("Thieu DKEY");
    wallet = new ethers.Wallet(key, provider);
    from = wallet.address;
    console.log("Deployer:", from);
    if (from.toLowerCase() !== DEPLOYER.toLowerCase()) {
      throw new Error("Deployer khong phai vi duoi 13 - DUNG, khong deploy");
    }
  }
  const bnbBal = await provider.getBalance(DEPLOYER);
  const crown = new ethers.Contract(CROWN, ["function balanceOf(address) view returns (uint256)", "function transfer(address,uint256) returns (bool)"], wallet || provider);
  const crownBal = await crown.balanceOf(DEPLOYER);
  console.log("Vi duoi 13 BNB:", ethers.formatEther(bnbBal), "| CROWN:", ethers.formatEther(crownBal));
  if (crownBal < CLAIM_FUND) throw new Error("Khong du 5,000,000 CROWN de nap claim");

  const wave3Args = [DEPLOYER, REGISTRY, CROWN, WBNB, BASE_URI];
  const wave3Factory = new ethers.ContractFactory(wave3Art.abi, wave3Art.bytecode, wallet || provider);
  const wave3DeployTx = await wave3Factory.getDeployTransaction(...wave3Args);
  wave3DeployTx.from = from;
  const wave3Gas = await provider.estimateGas(wave3DeployTx);
  console.log("Wave3 deploy gas uoc tinh:", wave3Gas.toString(), "| phi BNB:", ethers.formatEther(wave3Gas * GAS_PRICE));

  // Claim deploy gas needs a Wave3 address; estimate with deployer as placeholder
  // (constructor only stores addresses, gas is effectively identical).
  const claimFactory = new ethers.ContractFactory(claimArt.abi, claimArt.bytecode, wallet || provider);
  const claimDeployTx = await claimFactory.getDeployTransaction(DEPLOYER, CROWN, DEPLOYER, REGISTRY, DEPLOYER);
  claimDeployTx.from = from;
  const claimGas = await provider.estimateGas(claimDeployTx);
  console.log("Claim deploy gas uoc tinh:", claimGas.toString(), "| phi BNB:", ethers.formatEther(claimGas * GAS_PRICE));
  const totalFee = (wave3Gas + claimGas + 80000n) * GAS_PRICE; // + CROWN transfer
  console.log("Tong phi uoc tinh (gom chuyen CROWN):", ethers.formatEther(totalFee), "BNB");
  if (totalFee > bnbBal) throw new Error("Khong du BNB tra gas");

  if (estimateOnly) { console.log("ESTIMATE_ONLY: dung o day, khong deploy."); return; }

  // 1) Deploy Wave3
  console.log("Dang deploy DragonWave3...");
  const wave3 = await wave3Factory.deploy(...wave3Args, { gasPrice: GAS_PRICE });
  const wave3Tx = wave3.deploymentTransaction().hash;
  await wave3.waitForDeployment();
  const wave3Addr = await wave3.getAddress();
  const wave3Receipt = await provider.getTransactionReceipt(wave3Tx);
  console.log("DragonWave3 DEPLOYED:", wave3Addr, "| tx:", wave3Tx, "| block:", wave3Receipt.blockNumber, "| gas used:", wave3Receipt.gasUsed.toString());

  // Read back Wave3
  const checks = {
    owner: await wave3.owner(),
    registry: await wave3.AGENT_ID_REGISTRY(),
    crown: await wave3.CROWN(),
    wbnb: await wave3.WBNB(),
    mintOpen: (await wave3.MINT_OPEN()).toString(),
    mintClose: (await wave3.MINT_CLOSE()).toString(),
    maxSupply: (await wave3.MAX_SUPPLY()).toString(),
    freeSupply: (await wave3.FREE_SUPPLY()).toString(),
    paidSupply: (await wave3.PAID_SUPPLY()).toString(),
    paidPrice: (await wave3.PAID_PRICE()).toString(),
    tokenIdStart: (await wave3.TOKEN_ID_START()).toString(),
    baseURI: await wave3.baseURI(),
    totalMinted: (await wave3.totalMinted()).toString(),
  };
  console.log("Wave3 read-back:", JSON.stringify(checks));
  const expect = {
    owner: DEPLOYER, registry: REGISTRY, crown: CROWN, wbnb: WBNB,
    mintOpen: "1797732000", mintClose: "1798336800", maxSupply: "500",
    freeSupply: "100", paidSupply: "400", paidPrice: "2000000000000000",
    tokenIdStart: "1916", baseURI: BASE_URI, totalMinted: "0",
  };
  for (const k of Object.keys(expect)) {
    if (String(checks[k]).toLowerCase() !== String(expect[k]).toLowerCase()) {
      throw new Error(`Wave3 read-back SAI ${k}: ${checks[k]} != ${expect[k]} - DUNG, khong deploy claim`);
    }
  }

  // 2) Deploy Claim
  console.log("Dang deploy DragonWave3CrownClaim...");
  const claim = await claimFactory.deploy(DEPLOYER, CROWN, wave3Addr, REGISTRY, DEPLOYER, { gasPrice: GAS_PRICE });
  const claimTx = claim.deploymentTransaction().hash;
  await claim.waitForDeployment();
  const claimAddr = await claim.getAddress();
  const claimReceipt = await provider.getTransactionReceipt(claimTx);
  console.log("DragonWave3CrownClaim DEPLOYED:", claimAddr, "| tx:", claimTx, "| block:", claimReceipt.blockNumber, "| gas used:", claimReceipt.gasUsed.toString());

  const claimChecks = {
    owner: await claim.owner(),
    crown: await claim.CROWN(),
    wave3: await claim.WAVE3(),
    registry: await claim.AGENT_ID_REGISTRY(),
    feeRecipient: await claim.FEE_RECIPIENT(),
    claimAmount: (await claim.CLAIM_AMOUNT()).toString(),
    claimFee: (await claim.CLAIM_FEE()).toString(),
    claimDeadline: (await claim.CLAIM_DEADLINE()).toString(),
    tradingOpen: (await claim.TRADING_OPEN()).toString(),
  };
  console.log("Claim read-back:", JSON.stringify(claimChecks));
  const claimExpect = {
    owner: DEPLOYER, crown: CROWN, wave3: wave3Addr, registry: REGISTRY,
    feeRecipient: DEPLOYER, claimAmount: "10000000000000000000000",
    claimFee: "10000000000000", claimDeadline: "1798563600", tradingOpen: "1798736400",
  };
  for (const k of Object.keys(claimExpect)) {
    if (String(claimChecks[k]).toLowerCase() !== String(claimExpect[k]).toLowerCase()) {
      throw new Error(`Claim read-back SAI ${k}: ${claimChecks[k]} != ${claimExpect[k]} - DUNG, khong nap CROWN`);
    }
  }

  // 3) Fund claim with exactly 5,000,000 CROWN
  console.log("Dang chuyen 5,000,000 CROWN vao claim...");
  const fundTx = await crown.transfer(claimAddr, CLAIM_FUND, { gasPrice: GAS_PRICE });
  const fundReceipt = await fundTx.wait();
  const claimCrownBal = await crown.balanceOf(claimAddr);
  console.log("Nap CROWN tx:", fundTx.hash, "| block:", fundReceipt.blockNumber, "| gas used:", fundReceipt.gasUsed.toString(), "| so du CROWN claim:", ethers.formatEther(claimCrownBal));
  if (claimCrownBal !== CLAIM_FUND) throw new Error("So du CROWN claim khong dung 5,000,000");

  const out = {
    wave3: wave3Addr, wave3DeployTx: wave3Tx, wave3Block: wave3Receipt.blockNumber,
    wave3GasUsed: wave3Receipt.gasUsed.toString(), wave3ReadBack: checks,
    claim: claimAddr, claimDeployTx: claimTx, claimBlock: claimReceipt.blockNumber,
    claimGasUsed: claimReceipt.gasUsed.toString(), claimReadBack: claimChecks,
    claimFundTx: fundTx.hash, claimFundCrown: "5000000",
    deployer: DEPLOYER, deployedAt: new Date().toISOString(),
    standardJson: { wave3: wave3Art.standardJson, claim: claimArt.standardJson },
    verification: { sourcify: "pending", bscscan: "pending" },
  };
  fs.writeFileSync(path.join(ROOT, "deployed-wave3.json"), JSON.stringify(out, null, 2));
  console.log("XONG. Wave3 =", wave3Addr, "| Claim =", claimAddr);
  console.log("Da ghi deployed-wave3.json (khong chua khoa).");
}

main().catch((e) => { console.error("LOI:", e.message); process.exit(1); });
