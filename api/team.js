// Vercel function: GET /api/team?id=<FPL team ID>
//
// Relays a team's public squad to the dashboard's My Team tab. FPL's API
// sends no CORS headers, so the page can't fetch it from the browser.
// Read-only, two FPL paths, and only what the tab needs: the manager's own
// name and location are not passed on.
//
// FPL makes a squad public at each deadline, so this is the squad as of the
// latest deadline (transfers made since then aren't visible yet).

const BASE = "https://fantasy.premierleague.com/api";

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

// One retry after a short pause for a dropped connection, rate limit or
// server error: FPL sometimes fails a request that works a moment later.
async function get(path, retries = 1) {
  let resp;
  try {
    resp = await fetch(BASE + path, { headers: { "User-Agent": "Mozilla/5.0" } });
  } catch (e) {
    if (retries > 0) {
      await sleep(800);
      return get(path, retries - 1);
    }
    throw e;
  }
  if (!resp.ok) {
    if (retries > 0 && (resp.status === 429 || resp.status >= 500)) {
      await sleep(800);
      return get(path, retries - 1);
    }
    const err = new Error(`FPL answered ${resp.status}`);
    err.status = resp.status;
    throw err;
  }
  return resp.json();
}

async function handler(req, res) {
  const id = String((req.query && req.query.id) || "").trim();
  if (!/^\d{1,10}$/.test(id)) {
    res.status(400).json({ error: "A team ID is a number, like 1234567." });
    return;
  }
  try {
    const entry = await get(`/entry/${id}/`);
    const gw = entry.current_event;
    if (!gw) {
      res.status(404).json({ error: "This team hasn't played a gameweek yet." });
      return;
    }
    let picks = await get(`/entry/${id}/event/${gw}/picks/`);
    // A Free Hit squad only lasts its own week; the team (and bank) go
    // back to the week before.
    let freeHitReverted = false;
    if (picks.active_chip === "freehit" && gw > 1) {
      try {
        picks = await get(`/entry/${id}/event/${gw - 1}/picks/`);
        freeHitReverted = true;
      } catch (e) {
        // No squad the week before (team started that week): keep this one.
      }
    }
    const history = picks.entry_history || {};
    res.setHeader("Cache-Control", "s-maxage=300, stale-while-revalidate=600");
    res.status(200).json({
      id: Number(id),
      name: entry.name,
      gw,
      bank: (history.bank || 0) / 10,
      value: (history.value || 0) / 10,
      chip: freeHitReverted ? null : picks.active_chip || null,
      freeHitReverted,
      picks: (picks.picks || []).map(p => ({
        el: p.element,
        pos: p.position,
        c: !!p.is_captain,
        vc: !!p.is_vice_captain,
      })),
    });
  } catch (e) {
    if (e.status === 404) {
      res.status(404).json({ error: "No FPL team with that ID." });
    } else {
      res.status(502).json({ error: "Couldn't reach FPL just now. Try again in a minute." });
      console.error(`team ${id}: ${e.status ? `FPL answered ${e.status}` : `${e.name}: ${e.message}`}`);
    }
  }
}

module.exports = handler;
