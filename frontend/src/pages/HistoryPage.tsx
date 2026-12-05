import {
  Download,
  History as HistoryIcon,
  RefreshCw,
  Search,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Badge, Card, EmptyState, Note, SectionHeader, Spinner, Stat } from "../components/ui";
import { api, errorMessage, formatTime, humaniseLabel } from "../lib/api";
import type { HistoryItem } from "../lib/types";

const STATUS_TONE: Record<string, "ok" | "warn" | "bad" | "neutral" | "accent"> = {
  recognized: "accent",
  unsupported: "warn",
  manual: "neutral",
  edited: "neutral",
};

export function HistoryPage() {
  const [items, setItems] = useState<HistoryItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("all");
  const [source, setSource] = useState("all");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await api.history(200, 0);
      setItems(response.items);
      setTotal(response.total);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const filtered = useMemo(() => {
    const needle = search.trim().toLowerCase();
    return items.filter((item) => {
      if (status !== "all" && item.status !== status) return false;
      if (source !== "all" && item.source !== source) return false;
      if (!needle) return true;
      return (
        item.text.toLowerCase().includes(needle) ||
        item.glosses.join(" ").toLowerCase().includes(needle)
      );
    });
  }, [items, search, source, status]);

  const counts = useMemo(() => {
    return {
      recognized: items.filter((item) => item.status === "recognized").length,
      unsupported: items.filter((item) => item.status === "unsupported").length,
      manual: items.filter((item) => item.status === "manual" || item.status === "edited").length,
    };
  }, [items]);

  const removeItem = async (id: number) => {
    setBusy(true);
    try {
      await api.deleteHistory(id);
      setItems((current) => current.filter((item) => item.id !== id));
      setTotal((current) => Math.max(0, current - 1));
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const clearAll = async () => {
    if (!items.length) return;
    if (!window.confirm("Delete every saved transcript from this machine? This cannot be undone.")) {
      return;
    }
    setBusy(true);
    try {
      await api.clearHistory();
      setItems([]);
      setTotal(0);
      setError(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const exportJson = () => {
    const payload = {
      exported_at: new Date().toISOString(),
      note: "ISL Bridge local recognition history. Match scores are not calibrated probabilities.",
      total,
      items,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `isl-bridge-history-${new Date().toISOString().slice(0, 10)}.json`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="stack">
      <Note tone="info" title="Local by design">
        History contains transcript text only, stored in a local SQLite database. Camera frames and
        audio are never stored. Delete individual items or clear everything at any time.
      </Note>

      <div className="grid grid-4">
        <Stat label="Saved transcripts" value={total} hint="Maximum 200 loaded per view" icon={HistoryIcon} />
        <Stat label="Recognised" value={counts.recognized} hint="Saved from live or video" tone="accent" />
        <Stat label="Unsupported" value={counts.unsupported} hint="No verified sign was available" tone="warn" />
        <Stat label="Manual / edited" value={counts.manual} hint="Typed or corrected entries" />
      </div>

      <Card>
        <SectionHeader
          title="Transcript log"
          subtitle="Filter, review, export or delete locally saved sentences."
          icon={HistoryIcon}
          action={
            <div className="btn-row btn-row--tight">
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => void load()} disabled={loading || busy}>
                <RefreshCw size={14} className={loading ? "spin" : ""} aria-hidden="true" />
                Refresh
              </button>
              <button type="button" className="btn btn-ghost btn-sm" onClick={exportJson} disabled={!items.length}>
                <Download size={14} aria-hidden="true" />
                Export JSON
              </button>
              <button type="button" className="btn btn-danger btn-sm" onClick={() => void clearAll()} disabled={!items.length || busy}>
                <Trash2 size={14} aria-hidden="true" />
                Clear all
              </button>
            </div>
          }
        />

        <div className="filter-row">
          <label className="field field--grow">
            <span>Search text or gloss</span>
            <span className="input-with-icon">
              <Search size={15} aria-hidden="true" />
              <input
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search transcripts…"
              />
            </span>
          </label>
          <label className="field">
            <span>Status</span>
            <select value={status} onChange={(event) => setStatus(event.target.value)}>
              <option value="all">All statuses</option>
              <option value="recognized">Recognised</option>
              <option value="unsupported">Unsupported</option>
              <option value="manual">Manual</option>
              <option value="edited">Edited</option>
            </select>
          </label>
          <label className="field">
            <span>Source</span>
            <select value={source} onChange={(event) => setSource(event.target.value)}>
              <option value="all">All sources</option>
              <option value="live">Live</option>
              <option value="video">Video</option>
              <option value="manual">Manual</option>
            </select>
          </label>
        </div>

        {error ? <Note tone="bad" title="History request failed">{error}</Note> : null}

        {loading ? (
          <div className="center-pad">
            <Spinner label="Loading saved transcripts…" />
          </div>
        ) : items.length === 0 ? (
          <EmptyState icon={HistoryIcon} title="Nothing saved yet">
            Save a recognised sentence from Live Sign Recognition to build the log. Unsupported
            phrases can also be recorded for review.
          </EmptyState>
        ) : filtered.length === 0 ? (
          <EmptyState icon={Search} title="No matching transcripts">
            Clear the search or choose a different status/source filter.
          </EmptyState>
        ) : (
          <div className="table-wrap">
            <table className="table table--history">
              <thead>
                <tr>
                  <th scope="col">Transcript</th>
                  <th scope="col">Glosses</th>
                  <th scope="col">Status</th>
                  <th scope="col">Match score*</th>
                  <th scope="col">Source</th>
                  <th scope="col">Saved</th>
                  <th scope="col"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((item) => (
                  <tr key={item.id}>
                    <td className="table__text">{item.text}</td>
                    <td>
                      {item.glosses.length ? (
                        <div className="gloss-row">
                          {item.glosses.map((gloss, index) => (
                            <span className="gloss gloss--small" key={`${gloss}-${index}`}>
                              {humaniseLabel(gloss)}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <span className="muted small">—</span>
                      )}
                    </td>
                    <td>
                      <Badge tone={STATUS_TONE[item.status] ?? "neutral"}>{item.status}</Badge>
                    </td>
                    <td className="mono small">
                      {item.confidence === null ? "—" : item.confidence.toFixed(3)}
                    </td>
                    <td className="mono small">{item.source}</td>
                    <td className="small">{formatTime(item.created_at)}</td>
                    <td>
                      <button
                        type="button"
                        className="icon-button"
                        onClick={() => void removeItem(item.id)}
                        disabled={busy}
                        aria-label={`Delete transcript: ${item.text}`}
                        title="Delete this transcript"
                      >
                        <Trash2 size={15} aria-hidden="true" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="table-footer">
          <span className="muted small">
            Showing {filtered.length} of {items.length} loaded items · {total} stored in total
          </span>
          <span className="muted small">
            * DTW match similarity, not a calibrated probability.
          </span>
        </div>

        <p className="muted small card-footer-note">
          <ShieldCheck size={14} aria-hidden="true" />
          Privacy: this log lives only on this machine. Clearing it is immediate and permanent.
        </p>
      </Card>
    </div>
  );
}
