// The "Refresh now" button: asks GitHub to run the daily update straight away.
// Needs GITHUB_TOKEN in the Vercel project (Actions: read and write, this repository only).
const REPO = "akshitdandu-ai/Recommendations";
const WORKFLOW = `https://api.github.com/repos/${REPO}/actions/workflows/daily.yml`;
const MANUAL = `https://github.com/${REPO}/actions/workflows/daily.yml`;
const WAIT_MINUTES = 30; // anyone can press the button, so refreshes are spaced out

module.exports = async (req, res) => {
  if (req.method !== "POST") return res.status(405).json({ message: "Use the button on the page." });
  const token = process.env.GITHUB_TOKEN;
  if (!token) return res.status(200).json({ manual: MANUAL });
  const headers = { authorization: `Bearer ${token}`, accept: "application/vnd.github+json",
                    "user-agent": "stock-picks" };
  try {
    const list = await fetch(`${WORKFLOW}/runs?per_page=1`, { headers });
    if (!list.ok) throw new Error(`GitHub answered ${list.status}`);
    const last = (await list.json()).workflow_runs[0];
    if (last && last.status !== "completed")
      return res.status(200).json({ started: true, message: "An update is already running." });
    if (last && Date.now() - Date.parse(last.created_at) < WAIT_MINUTES * 60000)
      return res.status(200).json({ message: `Updated recently. Try again ${WAIT_MINUTES} minutes after the last run.` });
    const run = await fetch(`${WORKFLOW}/dispatches`, { method: "POST", headers,
      body: JSON.stringify({ ref: "claude/stock-picks" }) });
    if (!run.ok) throw new Error(`GitHub answered ${run.status}`);
    return res.status(200).json({ started: true, message: "Update started." });
  } catch (e) {
    return res.status(502).json({ message: `Could not start the update: ${e.message}`, manual: MANUAL });
  }
};
