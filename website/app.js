// DRAGON (BSC). Static frontend, ethers v6, BNB Smart Chain (56).
// Works in pre-launch mode until CONFIG.DEPLOYED is true and the
// contract addresses in config.js are filled in.

const ZERO = "0x0000000000000000000000000000000000000000";
const LIVE = CONFIG.DEPLOYED && CONFIG.NFT !== ZERO && CONFIG.MARKET !== ZERO;
const WAVE2_LIVE = CONFIG.DEPLOYED && CONFIG.NFT_WAVE2 && CONFIG.NFT_WAVE2 !== ZERO;
const WAVE3_LIVE = CONFIG.DEPLOYED && CONFIG.NFT_WAVE3 && CONFIG.NFT_WAVE3 !== ZERO;
const WAVE3_MINT_OPEN = 1797732000; // 20 Dec 2026 02:00 UTC
const WAVE3_MINT_CLOSE = 1798336800; // 27 Dec 2026 02:00 UTC
const CLAIM_LIVE = CONFIG.DEPLOYED && CONFIG.CLAIM !== ZERO;
const CLAIM_WAVE2_LIVE = CONFIG.DEPLOYED && CONFIG.CLAIM_WAVE2 && CONFIG.CLAIM_WAVE2 !== ZERO;
const LOCK_LIVE = CONFIG.DEPLOYED && CONFIG.LOCK !== ZERO;
const TOKEN_LIVE = CONFIG.DEPLOYED && CONFIG.TOKEN !== ZERO;

let readProvider = null;
let rpcIdx = 0;
let signer = null;
let account = null;
let totalMinted = 0; // wave 1. Minted count for the market scan (1..1005)
let totalMinted2 = 0; // wave 2. Used by the mint panel + market scan (1006..1005+totalMinted2)
let mintEndTs = 0;
let listingsCache = new Map();

// Unified market (DragonMarketV2): Wave 1 NFTs are tokenIds 1-1005,
// Wave 2 share ONE contract with tokenIds 1006-4000.
// Returns { address, abi } for the NFT contract that owns this tokenId.
function nftForToken(tokenId) {
  if (Number(tokenId) <= 1005) return { address: CONFIG.NFT, abi: NFT_ABI };
  return { address: CONFIG.NFT_WAVE2, abi: NFT_WAVE2_ABI };
}

/* ---------------- helpers ---------------- */
function $(id) { return document.getElementById(id); }
function shortAddr(a) { return a ? a.slice(0, 6) + "…" + a.slice(-4) : ""; }
function showStatus(html, ms) {
  const el = $("status");
  el.innerHTML = html;
  el.style.display = "block";
  if (ms) setTimeout(() => { el.style.display = "none"; }, ms);
}
function explorerTx(h) { return CONFIG.EXPLORER + "/tx/" + h; }
function explorerAddr(a) { return CONFIG.EXPLORER + "/address/" + a; }
function imgUrl(id) { const c = Math.min(4, Math.max(1, Math.ceil(id / 1000))); return CONFIG.IMAGE_BASES[c - 1] + "dragon-" + String(id).padStart(4, "0") + ".jpg"; }
function fmtDg(wei) {
  try {
    const s = ethers.formatUnits(wei, 18);
    const n = Number(s);
    return n.toLocaleString("en-US", { maximumFractionDigits: 0 });
  } catch (e) { return "-"; }
}

/* ---------------- sparkles ---------------- */
(function sparkles() {
  const box = $("sparkles");
  if (!box) return;
  for (let i = 0; i < 26; i++) {
    const s = document.createElement("i");
    s.style.left = (Math.random() * 100).toFixed(1) + "%";
    s.style.top = (Math.random() * 100).toFixed(1) + "%";
    s.style.animationDelay = (Math.random() * 3.2).toFixed(2) + "s";
    s.style.animationDuration = (2.4 + Math.random() * 2.4).toFixed(2) + "s";
    const sz = (2 + Math.random() * 3).toFixed(1);
    s.style.width = sz + "px";
    s.style.height = sz + "px";
    box.appendChild(s);
  }
})();

/* ---------------- gallery ---------------- */
const GALLERY_A = [1810, 1587, 1374, 2179, 1, 777, 1234, 2000];
const GALLERY_B = [42, 256, 512, 1000, 1500, 2222, 3000, 4000, 99, 888, 1666, 3333];
let galleryShown = 0;
function galleryCard(id) {
  const d = document.createElement("div");
  d.className = "card shine-wrap";
  d.innerHTML =
    '<img src="' + imgUrl(id) + '" alt="Dragon #' + id + '" loading="lazy">' +
    '<div class="body"><div class="name">Dragon #' + id + '</div>' +
    '<div class="seller">Generative · 1 of 4,000 · claims 100,000 $DG</div></div>';
  return d;
}
function renderGallery(ids) {
  const grid = $("galleryGrid");
  ids.forEach((id) => grid.appendChild(galleryCard(id)));
  galleryShown += ids.length;
}
renderGallery(GALLERY_A);
$("galleryMoreBtn").addEventListener("click", () => {
  const next = GALLERY_B.slice(galleryShown - GALLERY_A.length, galleryShown - GALLERY_A.length + 8);
  if (next.length) renderGallery(next);
  if (galleryShown >= GALLERY_A.length + GALLERY_B.length) $("galleryMoreBtn").style.display = "none";
});

/* ---------------- read provider + multicall ---------------- */
function getReadProvider() {
  if (!readProvider) readProvider = new ethers.JsonRpcProvider(CONFIG.RPC_URLS[0]);
  return readProvider;
}
async function withRpcFallback(fn) {
  let lastErr = null;
  for (let i = 0; i < CONFIG.RPC_URLS.length; i++) {
    try { return await fn(getReadProvider()); }
    catch (e) { lastErr = e; rpcIdx = (rpcIdx + 1) % CONFIG.RPC_URLS.length; readProvider = new ethers.JsonRpcProvider(CONFIG.RPC_URLS[rpcIdx]); }
  }
  throw lastErr;
}

// Batch eth_calls via Multicall3.aggregate; falls back to individual calls
// (Multicall3 may not be deployed on this chain, and public RPCs rate-limit).
async function multicall(calls) {
  const CHUNK = 100;
  const out = [];
  const mcIface = new ethers.Interface(MC_ABI);
  for (let i = 0; i < calls.length; i += CHUNK) {
    const chunk = calls.slice(i, i + CHUNK);
    try {
      const [, ret] = await withRpcFallback((p) => {
        const mc = new ethers.Contract(CONFIG.MULTICALL3, MC_ABI, p);
        return mc.aggregate(chunk);
      });
      out.push(...ret);
    } catch (e) {
      // Fallback: individual eth_call per item (slower, but works everywhere).
      const p = getReadProvider();
      for (const c of chunk) {
        try { out.push(await p.call({ to: c.target, data: c.callData })); }
        catch (e2) { out.push("0x"); }
      }
    }
  }
  return out;
}

async function fetchMeta(tokenId) {
  try {
    const r = await fetch(CONFIG.META_BASE + tokenId + ".json");
    if (!r.ok) return null;
    return await r.json();
  } catch (e) { return null; }
}

/* ---------------- countdowns ---------------- */
function pad2(n) { return String(n).padStart(2, "0"); }
function tickCountdown() {
  if (!mintEndTs) return;
  const now = Math.floor(Date.now() / 1000);
  let left = mintEndTs - now;
  if (left < 0) left = 0;
  $("cdH").textContent = pad2(Math.floor(left / 3600));
  $("cdM").textContent = pad2(Math.floor((left % 3600) / 60));
  $("cdS").textContent = pad2(left % 60);
}
setInterval(tickCountdown, 1000);

function lockCountdownText(releaseTs) {
  if (!releaseTs) return "6 months after deploy";
  const left = releaseTs - Math.floor(Date.now() / 1000);
  if (left <= 0) return "Unlocked ✅";
  const d = Math.floor(left / 86400);
  const h = Math.floor((left % 86400) / 3600);
  return d + "d " + h + "h";
}

/* ---------------- live state ---------------- */
// Mint panel shows WAVE 3 (DragonWave3), the current mint.
async function loadStats() {
  if (!LIVE) {
    $("mintCount").textContent = "0 / 500";
    $("freeLeftLine").textContent = "Free left: " + CONFIG.WAVE3_FREE + " / " + CONFIG.WAVE3_FREE;
    $("mintStateLine").textContent = "Wave 3 mint opens 20 Dec 2026 02:00 UTC";
    $("statMinted").textContent = "0 / 4,000";
    $("statMarket").textContent = "Not available";
    $("heroStatus").textContent = "✦ Wave 3 mint opens 20 Dec 2026 at 02:00 UTC. Connect your wallet to be ready.";
    $("mintFreeBtn").disabled = true;
    $("mintPaidBtn").disabled = true;
    $("claimBtn").disabled = true;
    return;
  }
  try {
    // Wave 1: total minted (market) + market fee. MarketV2 has no
    // tradingOpen(). Trading is always open once deployed.
    const [tm1, bps] = await withRpcFallback(async (p) => {
      const n = new ethers.Contract(CONFIG.NFT, NFT_ABI, p);
      const m = new ethers.Contract(CONFIG.MARKET, MKT_ABI, p);
      return [await n.totalMinted(), await m.ROYALTY_BPS()];
    });
    const open = true; // DragonMarketV2: always open
    totalMinted = Number(tm1);
    // Wave 2 total only feeds the overall minted stat. The mint panel is Wave 3.
    const tm2 = await withRpcFallback(async (p) => {
      const w = new ethers.Contract(CONFIG.NFT_WAVE2, NFT_WAVE2_ABI, p);
      return await w.totalMinted();
    });
    totalMinted2 = Number(tm2);
    const [tm3, fm3] = await withRpcFallback(async (p) => {
      const w = new ethers.Contract(CONFIG.NFT_WAVE3, NFT_WAVE3_ABI, p);
      return [await w.totalMinted(), await w.freeMinted()];
    });
    const totalMinted3 = Number(tm3);
    const freeLeft3 = CONFIG.WAVE3_FREE - Number(fm3);
    const nowSec = Math.floor(Date.now() / 1000);
    const mintState3 = nowSec < WAVE3_MINT_OPEN
      ? "Wave 3 mint opens 20 Dec 2026 02:00 UTC"
      : nowSec >= WAVE3_MINT_CLOSE
      ? "Wave 3 mint closed"
      : "Wave 3 mint live. Closes 27 Dec 2026 02:00 UTC";
    mintEndTs = 0;
    const cdBox = $("countdownBox");
    if (cdBox) cdBox.style.display = "none";
    const feePct = (Number(bps) / 100).toString();
    $("mintCount").textContent = totalMinted3 + " / " + CONFIG.WAVE3_TOTAL.toLocaleString("en-US");
    $("mintBar").style.width = Math.min(100, (totalMinted3 / CONFIG.WAVE3_TOTAL) * 100) + "%";
    $("freeLeftLine").textContent = "Free left: " + Math.max(0, freeLeft3) + " / " + CONFIG.WAVE3_FREE;
    $("mintStateLine").textContent = mintState3;
    $("statMinted").textContent = (totalMinted + totalMinted2 + totalMinted3) + " / 4,000";
    $("statMarket").textContent = open ? "Open · " + feePct + "% fee" : "Not open yet";
    $("heroStatus").textContent = nowSec < WAVE3_MINT_OPEN
      ? "✦ Wave 3 mint opens 20 Dec 2026 at 02:00 UTC. " + totalMinted3 + " / 500 minted · " + Math.max(0, freeLeft3) + " free left. Claim 10,000 CROWN per Dragon."
      : nowSec >= WAVE3_MINT_CLOSE
      ? "✦ Wave 3 mint has closed. " + totalMinted3 + " / 500 minted."
      : "✦ Wave 3 LIVE. " + totalMinted3 + " / 500 minted · " + Math.max(0, freeLeft3) + " free left. Mint closes 27 Dec 2026 at 02:00 UTC.";
    await refreshMintButtons();
  } catch (e) {
    $("mintStateLine").textContent = "Couldn't load mint info. Try refreshing the page.";
  }
}

async function refreshMintButtons() {
  const freeBtn = $("mintFreeBtn");
  const paidBtn = $("mintPaidBtn");
  if (!WAVE3_LIVE) { freeBtn.disabled = true; paidBtn.disabled = true; return; }
  try {
    const [fm3, pm3, tm3] = await withRpcFallback(async (pp) => {
      const w = new ethers.Contract(CONFIG.NFT_WAVE3, NFT_WAVE3_ABI, pp);
      return [await w.freeMinted(), await w.paidMinted(), await w.totalMinted()];
    });
    const freeLeft3 = CONFIG.WAVE3_FREE - Number(fm3);
    const paidLeft3 = CONFIG.WAVE3_PAID - Number(pm3);
    const totalLeft3 = CONFIG.WAVE3_TOTAL - Number(tm3);
    const nowSec = Math.floor(Date.now() / 1000);
    if (nowSec < WAVE3_MINT_OPEN || nowSec >= WAVE3_MINT_CLOSE || totalLeft3 <= 0) {
      freeBtn.disabled = true; paidBtn.disabled = true;
      const label = totalLeft3 <= 0 ? "Sold out" : nowSec < WAVE3_MINT_OPEN ? "Mint opens 20 Dec 02:00 UTC" : "Mint closed";
      freeBtn.textContent = label;
      paidBtn.textContent = label;
      return;
    }
    freeBtn.disabled = freeLeft3 <= 0;
    freeBtn.textContent = freeLeft3 <= 0 ? "Free sold out" : "Mint FREE · Agent ID";
    paidBtn.disabled = paidLeft3 <= 0;
    paidBtn.textContent = paidLeft3 <= 0 ? "Paid sold out" : "Mint · 0.002 BNB";
    if (account) {
      const [freeMine, paidMine] = await withRpcFallback(async (pp) => {
        const w = new ethers.Contract(CONFIG.NFT_WAVE3, NFT_WAVE3_ABI, pp);
        return [await w.freeMintedBy(account), await w.paidMintedBy(account)];
      });
      const myTotal = Number(freeMine) + Number(paidMine);
      $("myMintCount").textContent = myTotal + " / 4";
      $("myFreeClaimed").textContent = Number(freeMine) > 0 ? "yes" : "no";
      if (Number(freeMine) > 0) freeBtn.disabled = true;
      if (Number(paidMine) >= CONFIG.WAVE3_MAX_PAID) paidBtn.disabled = true;
      if (myTotal >= 1 + CONFIG.WAVE3_MAX_PAID) {
        freeBtn.disabled = true; paidBtn.disabled = true;
        $("mintNote").textContent = "This wallet already holds its maximum for Wave 3: 1 free + 3 paid Dragons.";
      }
    }
  } catch (e) { /* keep buttons as-is */ }
}

async function loadListings() {
  const box = $("listings");
  const grid = !!box; // market grid moved to the standalone market site. Stats only when no grid
  if (!LIVE) {
    if (grid) box.innerHTML = '<div class="empty">Market opens when the contracts go live. Check back soon.</div>';
    $("statListed").textContent = "-";
    $("statFloor").textContent = "-";
    return;
  }
  if (grid) box.innerHTML = '<div class="empty">Loading listings…</div>';
  try {
    if (totalMinted === 0) await loadStats();
    const mktIface = new ethers.Interface(MKT_ABI);
    // Unified market: scan Wave 1 (1..totalMinted) + Wave 2
    // (1006..1005+totalMinted2. Minting is sequential) + BabyDragon
    // (1..babyTotalMinted), all listed on the same market contract.
    const items = [];
    for (let i = 1; i <= totalMinted; i++) items.push({ nft: CONFIG.NFT, tokenId: i });
    const end2 = 1005 + (totalMinted2 || 0);
    for (let i = 1006; i <= end2; i++) items.push({ nft: CONFIG.NFT_WAVE2, tokenId: i });
    try {
      const babyTotal = Number(await withRpcFallback((p) => new ethers.Contract(CONFIG.BABY, NFT_ABI, p).totalMinted()));
      for (let i = 1; i <= babyTotal; i++) items.push({ nft: CONFIG.BABY, tokenId: i });
    } catch (e) { /* baby scan is best-effort; Dragon stats still show */ }
    const calls = items.map((it) => ({ target: CONFIG.MARKET, callData: mktIface.encodeFunctionData("getListing", [it.nft, it.tokenId]) }));
    const ret = await multicall(calls);
    listingsCache = new Map();
    const active = [];
    ret.forEach((r, i) => {
      try {
        const [seller, price, isActive] = mktIface.decodeFunctionResult("getListing", r);
        if (isActive) {
          const rec = { tokenId: items[i].tokenId, nft: items[i].nft, seller, priceWei: price, price: ethers.formatEther(price) };
          // Cache is keyed by Dragon tokenId for My Dragons; BabyDragon ids
          // overlap Wave 1 ids, so keep them out of the cache.
          if (items[i].nft !== CONFIG.BABY) listingsCache.set(items[i].tokenId, rec);
          active.push(rec);
        }
      } catch (e) { /* not listed */ }
    });
    active.sort((a, b) => parseFloat(a.price) - parseFloat(b.price));
    $("statListed").textContent = active.length;
    $("statFloor").textContent = active.length ? parseFloat(active[0].price).toString() : "-";
    if (!grid) return; // market grid moved to the standalone market site
    if (!active.length) { box.innerHTML = '<div class="empty">No Dragons listed for sale yet.</div>'; return; }
    box.innerHTML = "";
    for (const l of active) {
      const meta = await fetchMeta(l.tokenId);
      const img = (meta && meta.image && meta.image.startsWith("http")) ? meta.image : imgUrl(l.tokenId);
      const isMine = account && l.seller.toLowerCase() === account.toLowerCase();
      const card = document.createElement("div");
      card.className = "card shine-wrap";
      card.innerHTML =
        '<img src="' + img + '" alt="Dragon #' + l.tokenId + '" loading="lazy">' +
        '<div class="body"><div class="name">Dragon #' + l.tokenId + '</div>' +
        '<div class="price">' + l.price + ' BNB</div>' +
        '<div class="seller">Seller: ' + shortAddr(l.seller) + '</div>' +
        '<div class="actions">' +
        (isMine
          ? '<button class="btn btn-ghost small" data-act="cancel" data-id="' + l.tokenId + '">Cancel listing</button>'
          : '<button class="btn btn-gold small" data-act="buy" data-id="' + l.tokenId + '" data-price="' + l.priceWei.toString() + '">Buy now</button>') +
        "</div></div>";
      box.appendChild(card);
    }
    box.querySelectorAll("button[data-act]").forEach((b) => {
      b.addEventListener("click", () => {
        const id = Number(b.dataset.id);
        if (b.dataset.act === "buy") buyNft(id, b.dataset.price);
        if (b.dataset.act === "cancel") cancelListing(id);
      });
    });
  } catch (e) {
    if (grid) box.innerHTML = '<div class="empty">Couldn\'t load listings (network/RPC error). Click "Refresh" to try again.</div>';
  }
}

async function loadMyNfts() {
  const box = $("myNfts");
  if (!box) return; // My Dragons moved to the standalone market site
  if (!account) {
    box.innerHTML = '<div class="empty">Connect your wallet to view the Dragons you hold and list them for sale.</div>';
    return;
  }
  if (!LIVE) {
    box.innerHTML = '<div class="empty">The Dragons are still being forged. Your NFTs will show up here after mint opens.</div>';
    return;
  }
  box.innerHTML = '<div class="empty">Loading your Dragons…</div>';
  try {
    if (totalMinted === 0) await loadStats(); // totals are only set by loadStats. Avoid a false "no Dragons"
    // My Dragons: scan Wave 1 (1..totalMinted) + Wave 2 (1006..1005+totalMinted2).
    const nftIface = new ethers.Interface(NFT_ABI); // ownerOf signature is identical on both NFT contracts
    const items = [];
    for (let i = 1; i <= totalMinted; i++) items.push({ nft: CONFIG.NFT, tokenId: i });
    const end2 = 1005 + (totalMinted2 || 0);
    for (let i = 1006; i <= end2; i++) items.push({ nft: CONFIG.NFT_WAVE2, tokenId: i });
    const calls = items.map((it) => ({ target: it.nft, callData: nftIface.encodeFunctionData("ownerOf", [it.tokenId]) }));
    const ret = await multicall(calls);
    const mine = [];
    ret.forEach((r, i) => {
      try {
        const [owner] = nftIface.decodeFunctionResult("ownerOf", r);
        if (owner.toLowerCase() === account.toLowerCase()) mine.push(items[i].tokenId);
      } catch (e) { /* not minted yet */ }
    });
    if (!mine.length) {
      box.innerHTML = '<div class="empty">This wallet doesn\'t hold any Dragons yet. Mint one above!</div>';
      return;
    }
    const grid = document.createElement("div");
    grid.className = "grid";
    box.innerHTML = "";
    box.appendChild(grid);
    for (const id of mine) {
      const l = listingsCache.get(id);
      const card = document.createElement("div");
      card.className = "card shine-wrap";
      card.innerHTML =
        '<img src="' + imgUrl(id) + '" alt="Dragon #' + id + '" loading="lazy">' +
        '<div class="body"><div class="name">Dragon #' + id + '</div>' +
        (l
          ? '<div class="price">Listed: ' + l.price + ' BNB</div>' +
            '<div class="actions">' +
            '<button class="btn btn-ghost small" data-act="cancel" data-id="' + id + '">Cancel listing</button>' +
            '<button class="btn btn-ghost small" data-act="reprice" data-id="' + id + '">Change price</button>' +
            "</div>"
          : '<input type="number" min="0.0001" step="0.0001" placeholder="Price in BNB (≥ 0.0001)" data-price-input="' + id + '">' +
            '<div class="actions"><button class="btn btn-gold small" data-act="list" data-id="' + id + '">List for sale</button></div>') +
        "</div>";
      grid.appendChild(card);
    }
    grid.querySelectorAll("button[data-act]").forEach((b) => {
      b.addEventListener("click", () => {
        const id = Number(b.dataset.id);
        if (b.dataset.act === "list") {
          const inp = grid.querySelector('input[data-price-input="' + id + '"]');
          const v = parseFloat(inp ? inp.value : "");
          if (!v || v < 0.0001) { showStatus("Minimum listing price is 0.0001 BNB.", 4000); return; }
          listNft(id, v.toString());
        }
        if (b.dataset.act === "cancel") cancelListing(id);
        if (b.dataset.act === "reprice") {
          const v = prompt("Enter the new price (BNB, minimum 0.0001):");
          const f = parseFloat(v);
          if (!f || f < 0.0001) { showStatus("Invalid price.", 4000); return; }
          changePrice(id, f.toString());
        }
      });
    });
  } catch (e) {
    box.innerHTML = '<div class="empty">Couldn\'t load your Dragons (network/RPC error). Click "Refresh" to try again.</div>';
  }
}

/* ---------------- claim + lock + token ---------------- */
async function loadClaim() {
  if (!CLAIM_LIVE) {
    $("claimNote").textContent = "Wave 1 claims are open. 100,000 $DG per Wave 1 Dragon (Wave 2: 80,000 $DG), fee 0.00001 BNB per claim.";
    return;
  }
  try {
    const [amt, fee, start, deadline] = await withRpcFallback(async (p) => {
      const c = new ethers.Contract(CONFIG.CLAIM, CLAIM_ABI, p);
      return [await c.AMOUNT_PER_NFT(), await c.CLAIM_FEE(), await c.START_TIME(), await c.CLAIM_DEADLINE()];
    });
    $("claimFee").textContent = ethers.formatEther(fee);
    const startStr = new Date(Number(start) * 1000).toLocaleDateString("en-US", { timeZone: "Asia/Ho_Chi_Minh", day: "2-digit", month: "2-digit", year: "numeric" });
    const endStr = new Date(Number(deadline) * 1000).toLocaleDateString("en-US", { timeZone: "Asia/Ho_Chi_Minh", day: "2-digit", month: "2-digit", year: "numeric" });
    $("claimNote").textContent = "Claim window: " + startStr + " → " + endStr + " · " + fmtDg(amt) + " $DG per Dragon · Fee 0.00001 BNB per claim.";
    if (account) {
      const [cb, cd] = await withRpcFallback(async (p) => {
        const c = new ethers.Contract(CONFIG.CLAIM, CLAIM_ABI, p);
        return [await c.claimable(account), await c.claimed(account)];
      });
      $("claimBtn").disabled = BigInt(cb) === 0n;
      if (BigInt(cb) > 0n) $("claimBtn").textContent = "Claim " + fmtDg(cb) + " $DG";
    }
  } catch (e) {
    $("claimNote").textContent = "Couldn't load claim info. Try refreshing the page.";
  }
}

async function loadClaimWave2() {
  const box = $("wave2ClaimList");
  if (!box) return;
  if (!CLAIM_WAVE2_LIVE) {
    box.innerHTML = '<div class="empty">Wave 2 claim contract is not live yet.</div>';
    return;
  }
  if (!account) {
    box.innerHTML = '<div class="empty">Connect your wallet to see your Wave 2 Dragons and claim 80,000 $DG each.</div>';
    return;
  }
  box.innerHTML = '<div class="empty">Loading your Wave 2 Dragons…</div>';
  try {
    if (totalMinted2 === 0) await loadStats(); // totals are only set by loadStats. Avoid a false "no Dragons"
    const [amt, fee, deadline] = await withRpcFallback(async (p) => {
      const c = new ethers.Contract(CONFIG.CLAIM_WAVE2, CLAIM_WAVE2_ABI, p);
      return [await c.AMOUNT_PER_NFT(), await c.CLAIM_FEE(), await c.CLAIM_DEADLINE()];
    });
    const nowSec = Math.floor(Date.now() / 1000);
    const endStr = new Date(Number(deadline) * 1000).toLocaleDateString("en-US", { timeZone: "Asia/Ho_Chi_Minh", day: "2-digit", month: "2-digit", year: "numeric" });
    $("wave2ClaimNote").textContent = "Wave 2 claim: " + fmtDg(amt) + " $DG per Dragon · Fee 0.00001 BNB per claim · Deadline " + endStr + (nowSec > Number(deadline) ? " (closed)" : "");
    // Don't show active claim buttons while the claim contract holds 0 DG (claim would revert + waste gas).
    const claimDgBal = await withRpcFallback(async (p) => {
      const t = new ethers.Contract(CONFIG.TOKEN, ["function balanceOf(address) view returns (uint256)"], p);
      return await t.balanceOf(CONFIG.CLAIM_WAVE2);
    });
    if (claimDgBal === 0n) {
      $("wave2ClaimNote").textContent = "Wave 2 claim contract is empty. No $DG left to claim right now.";
      box.innerHTML = '<div class="empty">Wave 2 claim contract is empty. No $DG left to claim right now.</div>';
      return;
    }
    // Find user's Wave 2 NFTs by ownerOf over minted range (1006..1005+totalMinted2)
    const nftIface = new ethers.Interface(NFT_WAVE2_ABI);
    const startId = 1006;
    const endId = 1005 + (totalMinted2 || 0);
    const mine = [];
    if (endId >= startId) {
      const ids = [];
      for (let i = startId; i <= endId; i++) ids.push(i);
      const calls = ids.map((id) => ({ target: CONFIG.NFT_WAVE2, callData: nftIface.encodeFunctionData("ownerOf", [id]) }));
      const ret = await multicall(calls);
      ret.forEach((r, i) => {
        try {
          const [owner] = nftIface.decodeFunctionResult("ownerOf", r);
          if (owner.toLowerCase() === account.toLowerCase()) mine.push(ids[i]);
        } catch (e) { /* not minted yet */ }
      });
    }
    if (!mine.length) {
      box.innerHTML = '<div class="empty">This wallet doesn\'t hold any Wave 2 Dragons yet. Mint one above!</div>';
      return;
    }
    // Check claimable per tokenId
    const cIface = new ethers.Interface(CLAIM_WAVE2_ABI);
    const ccalls = mine.map((id) => ({ target: CONFIG.CLAIM_WAVE2, callData: cIface.encodeFunctionData("claimable", [id]) }));
    const cret = await multicall(ccalls);
    let total = 0n;
    const rows = [];
    cret.forEach((r, i) => {
      let v = 0n;
      try { [v] = cIface.decodeFunctionResult("claimable", r); } catch (e) { v = 0n; }
      if (v > 0n) total += v;
      rows.push({ id: mine[i], amount: v });
    });
    if (total === 0n) {
      box.innerHTML = '<div class="empty">All your Wave 2 Dragons have already claimed their 80,000 $DG.</div>';
      return;
    }
    const grid = document.createElement("div");
    grid.className = "grid";
    rows.filter((r) => r.amount > 0n).forEach((r) => {
      const card = document.createElement("div");
      card.className = "card";
      card.innerHTML = '<div class="card-img"><img src="' + imgUrl(r.id) + '" alt="Dragon #' + r.id + '" loading="lazy"></div>'
        + '<div class="card-body"><div class="card-title">Dragon #' + r.id + '</div>'
        + '<div class="card-sub">' + fmtDg(r.amount) + ' $DG claimable</div>'
        + '<button class="btn btn-gold small" data-w2claim="' + r.id + '">Claim 80,000 $DG</button></div>';
      grid.appendChild(card);
    });
    box.innerHTML = "";
    box.appendChild(grid);
    grid.querySelectorAll("[data-w2claim]").forEach((b) => {
      b.addEventListener("click", () => claimWave2(Number(b.dataset.w2claim)));
    });
  } catch (e) {
    box.innerHTML = '<div class="empty">Couldn\'t load Wave 2 claim info. Try refreshing the page.</div>';
  }
}

async function claimWave2(tokenId) {
  const s = await ensureSigner();
  if (!s || !CLAIM_WAVE2_LIVE) return;
  const c = new ethers.Contract(CONFIG.CLAIM_WAVE2, CLAIM_WAVE2_ABI, s);
  const fee = await c.CLAIM_FEE();
  await sendTx("Claim 80,000 $DG for Dragon #" + tokenId, () => c.claim(tokenId, { value: fee }));
  await loadClaimWave2();
}

async function loadLock() {
  if (!LOCK_LIVE) {
    $("lockCountdown").textContent = "6 months";
    return;
  }
  try {
    const [rel, ben] = await withRpcFallback(async (p) => {
      const l = new ethers.Contract(CONFIG.LOCK, LOCK_ABI, p);
      return [await l.releaseTime(), await l.beneficiary()];
    });
    $("lockCountdown").textContent = lockCountdownText(Number(rel));
    setInterval(() => { $("lockCountdown").textContent = lockCountdownText(Number(rel)); }, 30000);
  } catch (e) {
    $("lockCountdown").textContent = "6 months";
  }
}

/* ---------------- wallet + tx ---------------- */
async function ensureSigner() {
  if (!window.ethereum) { showStatus("No wallet found (MetaMask / Binance Wallet). Please install a wallet and reload the page.", 6000); return null; }
  if (!signer) { showStatus("Please connect your wallet first.", 4000); return null; }
  const net = await signer.provider.getNetwork();
  if (Number(net.chainId) !== CONFIG.CHAIN_ID) {
    try {
      await window.ethereum.request({ method: "wallet_switchEthereumChain", params: [{ chainId: CONFIG.CHAIN_ID_HEX }] });
    } catch (e) {
      try {
        await window.ethereum.request({
          method: "wallet_addEthereumChain",
          params: [{
            chainId: CONFIG.CHAIN_ID_HEX, chainName: CONFIG.CHAIN_NAME,
            nativeCurrency: { name: "BNB", symbol: "BNB", decimals: 18 },
            rpcUrls: CONFIG.RPC_URLS, blockExplorerUrls: [CONFIG.EXPLORER],
          }],
        });
      } catch (e2) { showStatus("Please switch your wallet to BNB Smart Chain (chain 56) and try again.", 5000); return null; }
    }
    const bp = new ethers.BrowserProvider(window.ethereum);
    signer = await bp.getSigner();
  }
  return signer;
}

async function sendTx(label, fn) {
  try {
    showStatus(label + ". Waiting for confirmation in your wallet…");
    const tx = await fn();
    showStatus(label + '. Sent, waiting for confirmation… <a href="' + explorerTx(tx.hash) + '" target="_blank" rel="noopener">view on explorer</a>');
    const rc = await tx.wait();
    if (rc.status === 1) {
      showStatus(label + '. Successful ✅ <a href="' + explorerTx(tx.hash) + '" target="_blank" rel="noopener">view on explorer</a>', 8000);
    } else {
      showStatus(label + ". Transaction failed on-chain.", 6000);
    }
    await refreshAll();
  } catch (e) {
    const msg = (e && e.reason) || (e && e.message) || "unknown error";
    showStatus(label + ". Error: " + msg.slice(0, 160), 7000);
  }
}

async function mintFree() {
  const s = await ensureSigner();
  if (!s || !WAVE3_LIVE) return;
  const nft = new ethers.Contract(CONFIG.NFT_WAVE3, NFT_WAVE3_ABI, s);
  await sendTx("Mint Wave 3 Dragon (FREE)", () => nft.freeMint());
}
async function mintPaid() {
  const s = await ensureSigner();
  if (!s || !WAVE3_LIVE) return;
  const nft = new ethers.Contract(CONFIG.NFT_WAVE3, NFT_WAVE3_ABI, s);
  await sendTx("Mint Wave 3 Dragon (0.002 BNB)", () => nft.paidMint(1, { value: ethers.parseEther(CONFIG.WAVE3_PRICE_BNB) }));
}
async function claimDg() {
  const s = await ensureSigner();
  if (!s || !CLAIM_LIVE) return;
  const c = new ethers.Contract(CONFIG.CLAIM, CLAIM_ABI, s);
  const fee = await c.CLAIM_FEE();
  await sendTx("Claim $DG", () => c.claim({ value: fee }));
}
async function buyNft(tokenId, priceWei) {
  const s = await ensureSigner();
  if (!s || !LIVE) return;
  const mkt = new ethers.Contract(CONFIG.MARKET, MKT_ABI, s);
  const nftAddr = nftForToken(tokenId).address;
  await sendTx("Buy Dragon #" + tokenId, () => mkt.buy(nftAddr, tokenId, { value: priceWei }));
}
async function listNft(tokenId, priceBnb) {
  const s = await ensureSigner();
  if (!s || !LIVE) return;
  const priceWei = ethers.parseEther(priceBnb);
  const nftInfo = nftForToken(tokenId);
  const nft = new ethers.Contract(nftInfo.address, nftInfo.abi, s);
  const mkt = new ethers.Contract(CONFIG.MARKET, MKT_ABI, s);
  const approved = await nft.getApproved(tokenId);
  if (approved.toLowerCase() !== CONFIG.MARKET.toLowerCase()) {
    await sendTx("Approve market for Dragon #" + tokenId, () => nft.approve(CONFIG.MARKET, tokenId));
  }
  await sendTx("List Dragon #" + tokenId + " for " + priceBnb + " BNB", () => mkt.list(nftInfo.address, tokenId, priceWei, { value: 0 }));
}
async function cancelListing(tokenId) {
  const s = await ensureSigner();
  if (!s || !LIVE) return;
  const mkt = new ethers.Contract(CONFIG.MARKET, MKT_ABI, s);
  const nftAddr = nftForToken(tokenId).address;
  await sendTx("Cancel listing for Dragon #" + tokenId, () => mkt.cancel(nftAddr, tokenId));
}
async function changePrice(tokenId, priceBnb) {
  const s = await ensureSigner();
  if (!s || !LIVE) return;
  const mkt = new ethers.Contract(CONFIG.MARKET, MKT_ABI, s);
  const nftAddr = nftForToken(tokenId).address;
  await sendTx("Change price of Dragon #" + tokenId + " to " + priceBnb + " BNB", () => mkt.setPrice(nftAddr, tokenId, ethers.parseEther(priceBnb)));
}

async function addDgToWallet() {
  if (!TOKEN_LIVE) { showStatus("$DG is not deployed yet. Check back after launch.", 4000); return; }
  if (!window.ethereum) { showStatus("No wallet found.", 4000); return; }
  try {
    await window.ethereum.request({
      method: "wallet_watchAsset",
      params: { type: "ERC20", options: { address: CONFIG.TOKEN, symbol: "DG", decimals: 18, image: imgUrl(1810) } },
    });
  } catch (e) { showStatus("Couldn't add $DG to your wallet.", 4000); }
}

async function connectWallet() {
  if (typeof ethers === "undefined") { showStatus("Network library failed to load. Check your connection and reload.", 5000); return; }
  if (!window.ethereum) { showStatus("No wallet found (MetaMask / Binance Wallet). Please install a wallet and reload the page.", 6000); return; }
  try {
    const bp = new ethers.BrowserProvider(window.ethereum);
    const accounts = await bp.send("eth_requestAccounts", []);
    signer = await bp.getSigner();
    account = accounts[0];
    const net = await bp.getNetwork();
    if (Number(net.chainId) !== CONFIG.CHAIN_ID) {
      showStatus("Connected. Please switch your wallet to BNB Smart Chain (chain 56).", 5000);
    }
    $("connectBtn").textContent = shortAddr(account);
    await refreshMintButtons();
    await loadMyNfts();
    await loadClaim();
    await loadClaimWave2();
  } catch (e) {
    showStatus("Failed to connect wallet: " + ((e && e.message) || "").slice(0, 120), 5000);
  }
}

async function refreshAll() {
  await loadStats();
  await loadListings();
  await loadClaim();
  await loadClaimWave2();
  if (account) await loadMyNfts();
}

/* ---------------- live auto-refresh (30s): pool + claim balances ---------------- */
// Mint numbers are already refreshed live by loadStats(); this adds the pool
// reserves and claim-fund balances, which used to be static text only.
// On any RPC/decode failure nothing is changed. The static numbers stay.
const POOL_PAIR = "0xe6cf0841aa5e87bd98795f14b4bb20fe39040fd3";
const POND = "0x6A1088613E56EEEb6ad5EdECE953490CF1968638";
const LIVE_IFACE = new ethers.Interface([
  "function getReserves() view returns (uint112 reserve0, uint112 reserve1, uint32 blockTimestampLast)",
  "function balanceOf(address account) view returns (uint256)"
]);
function fmtPoolDg(wei) {
  return (Number(ethers.formatUnits(wei, 18)) / 1e6).toFixed(1) + "M";
}
function fmtPoolBnb(wei) {
  return parseFloat(ethers.formatUnits(wei, 18)).toFixed(5).replace(/0+$/, "").replace(/\.$/, "");
}
function fmtLiveInt(n) { return n.toLocaleString("en-US"); }
function setLiveText(id, txt) { const el = $(id); if (el) el.textContent = txt; }
async function refreshLiveStats() {
  try {
    const res = await multicall([
      { target: POOL_PAIR, callData: LIVE_IFACE.encodeFunctionData("getReserves") },
      { target: CONFIG.TOKEN, callData: LIVE_IFACE.encodeFunctionData("balanceOf", [CONFIG.CLAIM_WAVE2]) },
      { target: CONFIG.TOKEN, callData: LIVE_IFACE.encodeFunctionData("balanceOf", [CONFIG.CLAIM]) },
      { target: CONFIG.TOKEN, callData: LIVE_IFACE.encodeFunctionData("balanceOf", [POND]) },
      { target: CONFIG.TOKEN, callData: LIVE_IFACE.encodeFunctionData("balanceOf", [CONFIG.OWNER]) },
      { target: CONFIG.TOKEN, callData: LIVE_IFACE.encodeFunctionData("balanceOf", [CONFIG.ARENA]) },
      { target: CONFIG.TOKEN, callData: LIVE_IFACE.encodeFunctionData("balanceOf", [CONFIG.CUP]) }
    ]);
    const [r0, r1] = LIVE_IFACE.decodeFunctionResult("getReserves", res[0]);
    const balW2 = LIVE_IFACE.decodeFunctionResult("balanceOf", res[1])[0];
    const balW1 = LIVE_IFACE.decodeFunctionResult("balanceOf", res[2])[0];
    const balPond = LIVE_IFACE.decodeFunctionResult("balanceOf", res[3])[0];
    const balA4 = LIVE_IFACE.decodeFunctionResult("balanceOf", res[4])[0];
    const balArena = LIVE_IFACE.decodeFunctionResult("balanceOf", res[5])[0];
    const balCup = LIVE_IFACE.decodeFunctionResult("balanceOf", res[6])[0];
    const dg = fmtPoolDg(r0), bnb = fmtPoolBnb(r1);
    document.querySelectorAll(".livePoolDg").forEach((el) => { el.textContent = dg; });
    document.querySelectorAll(".livePoolBnb").forEach((el) => { el.textContent = bnb; });
    document.querySelectorAll(".livePondPool").forEach((el) => { el.textContent = fmtPoolDg(balPond); });
    const claimsW2 = balW2 / (80000n * 10n ** 18n);
    const totalStr = fmtLiveInt(Number(ethers.formatUnits(balW1 + balW2, 18)));
    const w2Str = fmtLiveInt(Number(ethers.formatUnits(balW2, 18)));
    const w1Str = fmtLiveInt(Number(ethers.formatUnits(balW1, 18)));
    setLiveText("claimTotalTok", totalStr); setLiveText("claimW1Tok", w1Str); setLiveText("claimW2Tok", w2Str);
    setLiveText("claimTotalLead", totalStr); setLiveText("claimW2Lead", w2Str);
    setLiveText("claimW2LeftLead", fmtLiveInt(Number(claimsW2)));
    // Claim-count boxes + pool total, live from the two claim contracts' DG balances.
    // W1 was funded with 400,000,000 DG (1,005 NFTs x 100,000); W2 with 41,840,000 DG (523 x 80,000).
    const balW1Dg = Number(ethers.formatUnits(balW1, 18));
    const balW2Dg = Number(ethers.formatUnits(balW2, 18));
    const claimsMadeW1 = Math.max(0, Math.min(1005, Math.round((400000000 - balW1Dg) / 100000)));
    const claimsMadeW2 = Math.max(0, Math.round((41840000 - balW2Dg) / 80000));
    setLiveText("claimedAmt", String(claimsMadeW1));
    setLiveText("claimableAmt", String(1005 - claimsMadeW1));
    setLiveText("wave2ClaimableAmt", String(claimsMadeW2));
    setLiveText("wave2ClaimsLeft", String(Number(claimsW2)));
    setLiveText("claimPool", ((balW1Dg + balW2Dg) / 1e6).toFixed(1) + "M");
    setLiveText("wave2ClaimsLeft", fmtLiveInt(Number(claimsW2)));
    // Outside wallets + project wallet DG, live from balances. Total supply 1,000,000,000 DG; Lock holds a fixed 200,000,000 DG.
    const balA4Dg = Number(ethers.formatUnits(balA4, 18));
    const balArenaDg = Number(ethers.formatUnits(balArena, 18));
    const balCupDg = Number(ethers.formatUnits(balCup, 18));
    const poolDg = Number(ethers.formatUnits(r0, 18));
    const balPondDg = Number(ethers.formatUnits(balPond, 18));
    const outside = 1000000000 - (balW1Dg + balW2Dg + 200000000 + poolDg + balPondDg + balA4Dg + balArenaDg + balCupDg);
    setLiveText("outsideWallets", (outside / 1e6).toFixed(1) + "M");
    setLiveText("projectWalletDg", (balA4Dg / 1e6).toFixed(1) + "M");
  } catch (e) { /* keep the placeholders on screen */ }
}

/* ---------------- wire up ---------------- */
$("connectBtn").addEventListener("click", connectWallet);
$("refreshBtn").addEventListener("click", refreshAll);
$("mintFreeBtn").addEventListener("click", mintFree);
$("mintPaidBtn").addEventListener("click", mintPaid);
$("claimBtn").addEventListener("click", claimDg);
$("addDgBtn").addEventListener("click", addDgToWallet);

function setContractLinks() {
  const links = [
    ["mktLink", CONFIG.MARKET], ["nftLink", CONFIG.NFT],
    ["nft2Link", CONFIG.NFT_WAVE2],
    ["dgLink", CONFIG.TOKEN], ["lockLink", CONFIG.LOCK],
  ];
  links.forEach(([id, addr]) => {
    const el = $(id);
    if (!el) return;
    if (addr && addr !== ZERO) {
      el.textContent = shortAddr(addr);
      el.href = explorerAddr(addr);
    }
  });
}
setContractLinks();

if (window.ethereum) {
  window.ethereum.on("accountsChanged", (accs) => {
    account = accs.length ? accs[0] : null;
    signer = null;
    $("connectBtn").textContent = account ? shortAddr(account) : "Connect wallet";
    refreshMintButtons();
    loadMyNfts();
    loadClaim();
    loadClaimWave2();
  });
  window.ethereum.on("chainChanged", () => window.location.reload());
}

if (typeof ethers === "undefined") {
  showStatus("Network library failed to load. The page works for browsing, but wallet features need a connection. Reload to retry.", 8000);
} else {
  refreshAll();
  loadLock();
  refreshLiveStats();
  setInterval(loadStats, 30000);
  setInterval(refreshLiveStats, 30000);
}
