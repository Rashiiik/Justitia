"use client";

import { type PointerEvent as ReactPointerEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Alert, Empty, Tag } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { words } from "@/lib/labels";
import type {
  AnalysisVersionsResponse,
  ArgumentDetailView,
  ArgumentMapArgument,
  ArgumentMapEdge,
  ArgumentMapPremise,
  ArgumentMapResponse,
  ArgumentsListResponse,
  PremiseImpactResponse,
  PremiseType,
} from "@/lib/types";

type SelectedNode = { kind: "argument"; id: string } | { kind: "premise"; id: string } | null;

interface PlacedNode {
  key: string;
  kind: "argument" | "premise";
  id: string;
  col: 0 | 1 | 2 | 3;
  x: number;
  y: number;
  w: number;
  h: number;
  arg?: ArgumentMapArgument;
  premise?: ArgumentMapPremise;
}

const COL_X = [28, 338, 658, 956] as const;
const COL_W = [248, 248, 238, 258] as const;
const ARG_H = 104;
const ARG_GAP = 28;
const PREM_H = 54;
const PREM_GAP = 14;
const PAD_TOP = 64;
const PAD_BOTTOM = 36;
const PAD_RIGHT = 32;

const PREMISE_LABEL: Record<PremiseType, string> = {
  document: "Document",
  evidence: "Evidence",
  claim: "Claim",
  passage: "Passage",
};

const IMPACT_TONE = {
  unaffected: "good",
  weakened: "warn",
  compromised: "bad",
} as const;

const PREMISE_TONE = {
  active: "good",
  disputed: "warn",
  excluded: "bad",
} as const;

function sectionLabel(section: string | null): string {
  if (!section) return "General";
  const parts = section.split(":");
  if (parts.length === 2) {
    return `${words(parts[0])} s.${parts[1]}`;
  }
  return section;
}

function wrapLines(text: string, maxChars: number, maxLines: number): string[] {
  const clean = (text || "").replace(/\s+/g, " ").trim();
  if (!clean) return [""];
  const tokens = clean.split(" ");
  const lines: string[] = [];
  let cur = "";
  for (const tok of tokens) {
    const candidate = cur ? `${cur} ${tok}` : tok;
    if (candidate.length <= maxChars) {
      cur = candidate;
    } else {
      if (cur) lines.push(cur);
      if (lines.length === maxLines) {
        const last = lines[maxLines - 1];
        lines[maxLines - 1] = last.length > maxChars - 1 ? `${last.slice(0, maxChars - 1)}…` : `${last}…`;
        return lines;
      }
      cur = tok.length > maxChars ? `${tok.slice(0, maxChars - 1)}…` : tok;
    }
  }
  if (cur) {
    if (lines.length === maxLines) {
      const last = lines[maxLines - 1];
      lines[maxLines - 1] = last.length > maxChars - 1 ? `${last.slice(0, maxChars - 1)}…` : `${last}…`;
    } else {
      lines.push(cur);
    }
  }
  return lines;
}

function statusStroke(kind: "argument" | "premise", status: string, selected: boolean): string {
  if (selected) return "#1f2fbf";
  if (kind === "argument") {
    if (status === "compromised") return "#b3141c";
    if (status === "weakened") return "#b86b14";
    return "#cfd4e2";
  }
  if (status === "excluded") return "#b3141c";
  if (status === "disputed") return "#b86b14";
  return "#cfd4e2";
}

function statusFill(kind: "argument" | "premise", status: string): string {
  if (kind === "argument") {
    if (status === "compromised") return "#fff5f5";
    if (status === "weakened") return "#fffaf2";
    return "#ffffff";
  }
  if (status === "excluded") return "#fff5f5";
  if (status === "disputed") return "#fffaf2";
  return "#f9fafc";
}

function premiseAccent(t: PremiseType): string {
  switch (t) {
    case "document":
      return "#1f2fbf";
    case "evidence":
      return "#0f766e";
    case "claim":
      return "#6d28d9";
    case "passage":
      return "#475569";
  }
}

function formatReviewEntry(entry: unknown): string {
  if (typeof entry === "string") return entry;
  if (entry && typeof entry === "object") {
    const rec = entry as Record<string, unknown>;
    const main = rec.note ?? rec.reason ?? rec.description ?? rec.claim ?? rec.text ?? rec.citation_display;
    if (typeof main === "string" && main.trim()) return main;
    return JSON.stringify(rec);
  }
  return String(entry ?? "");
}

function edgeCurve(from: PlacedNode, to: PlacedNode, relType: "RELIES_ON" | "COUNTERS"): string {
  if (relType === "COUNTERS") {
    // Defence (col 1) -> Prosecution (col 0)
    const x1 = from.x;
    const y1 = from.y + from.h / 2;
    const x2 = to.x + to.w;
    const y2 = to.y + to.h / 2;
    const dx = Math.max(28, Math.abs(x1 - x2) * 0.45);
    return `M ${x1} ${y1} C ${x1 - dx} ${y1}, ${x2 + dx} ${y2}, ${x2} ${y2}`;
  }
  // Argument (col 0/1) -> Premise (col 2/3)
  const x1 = from.x + from.w;
  const y1 = from.y + from.h / 2;
  const x2 = to.x;
  const y2 = to.y + to.h / 2;
  const dx = Math.max(40, Math.abs(x2 - x1) * 0.46);
  return `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;
}

export function ArgumentMapGraph({
  caseId,
  caseStatus,
  canEdit,
  canDecide,
  fullPage = false,
}: {
  caseId: string;
  caseStatus: "open" | "closed";
  canEdit: boolean;
  canDecide: boolean;
  fullPage?: boolean;
}) {
  const [mapData, setMapData] = useState<ArgumentMapResponse | null>(null);
  const [detailsById, setDetailsById] = useState<Record<string, ArgumentDetailView>>({});
  const [versions, setVersions] = useState<AnalysisVersionsResponse["versions"]>([]);
  const [versionId, setVersionId] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [selected, setSelected] = useState<SelectedNode>(null);
  const [hovered, setHovered] = useState<SelectedNode>(null);
  const [search, setSearch] = useState("");
  const [typeFilters, setTypeFilters] = useState<Record<PremiseType, boolean>>({
    document: true,
    evidence: true,
    claim: true,
    passage: true,
  });
  const [showCounters, setShowCounters] = useState(true);
  const [showReliesOn, setShowReliesOn] = useState(true);
  const [onlyFlaggedPremises, setOnlyFlaggedPremises] = useState(false);
  const [showUnlinkedPremises, setShowUnlinkedPremises] = useState(false);

  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const dragRef = useRef<{ x: number; y: number; px: number; py: number } | null>(null);
  const [dragging, setDragging] = useState(false);

  const [actionBusy, setActionBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);

  const fetchAll = useCallback(
    async (targetVersionId?: string) => {
      setLoading(true);
      setLoadError(null);
      setNotFound(false);
      const qs = targetVersionId ? `?version_id=${encodeURIComponent(targetVersionId)}` : "";
      try {
        const [amap, argsRes, verRes] = await Promise.all([
          api<ArgumentMapResponse>("GET", `/cases/${caseId}/argument-map${qs}`),
          api<ArgumentsListResponse>("GET", `/cases/${caseId}/arguments${qs}`),
          api<AnalysisVersionsResponse>("GET", `/cases/${caseId}/analysis-versions`),
        ]);
        setMapData(amap);
        const byId: Record<string, ArgumentDetailView> = {};
        for (const item of argsRes.arguments) {
          byId[item.argument.argument_id] = item;
        }
        setDetailsById(byId);
        setVersions(verRes.versions);
        if (!targetVersionId && amap.version?.version_id) {
          setVersionId(amap.version.version_id);
        }
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) {
          setMapData(null);
          setDetailsById({});
          setNotFound(true);
        } else {
          setLoadError(err instanceof Error ? err.message : "Could not load the argument map.");
        }
      } finally {
        setLoading(false);
      }
    },
    [caseId],
  );

  useEffect(() => {
    void fetchAll(versionId || undefined);
  }, [fetchAll, versionId]);

  const layout = useMemo(() => {
    if (!mapData) {
      return {
        nodes: [] as PlacedNode[],
        nodeByKey: new Map<string, PlacedNode>(),
        visibleEdges: [] as ArgumentMapEdge[],
        width: 1246,
        height: 400,
        colLabels: [] as { col: number; x: number; w: number; title: string; count: number }[],
      };
    }

    const q = search.trim().toLowerCase();
    const matchesText = (s: string) => !q || s.toLowerCase().includes(q);

    // Build argument columns
    const pros = mapData.arguments
      .filter((a) => a.side === "prosecution")
      .sort((a, b) => (a.charged_section ?? "").localeCompare(b.charged_section ?? "") || a.title.localeCompare(b.title));
    const defs = mapData.arguments.filter((a) => a.side === "defence");

    const prosIndex = new Map<string, number>();
    pros.forEach((p, idx) => prosIndex.set(p.argument_id, idx));

    const defToPros = new Map<string, string>();
    for (const e of mapData.edges) {
      if (e.rel_type === "COUNTERS" && e.target_type === "argument" && !defToPros.has(e.argument_id)) {
        defToPros.set(e.argument_id, e.target_id);
      }
    }

    const orderedDefs = [...defs].sort((a, b) => {
      const ia = prosIndex.get(defToPros.get(a.argument_id) ?? "") ?? 999;
      const ib = prosIndex.get(defToPros.get(b.argument_id) ?? "") ?? 999;
      if (ia !== ib) return ia - ib;
      return (a.charged_section ?? "").localeCompare(b.charged_section ?? "") || a.title.localeCompare(b.title);
    });

    const nodeByKey = new Map<string, PlacedNode>();
    const nodes: PlacedNode[] = [];
    const argY = new Map<string, number>();

    pros.forEach((arg, idx) => {
      const y = PAD_TOP + idx * (ARG_H + ARG_GAP);
      const node: PlacedNode = {
        key: `argument:${arg.argument_id}`,
        kind: "argument",
        id: arg.argument_id,
        col: 0,
        x: COL_X[0],
        y,
        w: COL_W[0],
        h: ARG_H,
        arg,
      };
      nodes.push(node);
      nodeByKey.set(node.key, node);
      argY.set(arg.argument_id, y + ARG_H / 2);
    });

    orderedDefs.forEach((arg, idx) => {
      const targetId = defToPros.get(arg.argument_id);
      const targetIdx = targetId !== undefined ? prosIndex.get(targetId) : undefined;
      let y = targetIdx !== undefined ? PAD_TOP + targetIdx * (ARG_H + ARG_GAP) : PAD_TOP + idx * (ARG_H + ARG_GAP);
      // Avoid vertical overlap if multiple defence arguments counter the same prosecution argument
      while (nodes.some((n) => n.col === 1 && Math.abs(n.y - y) < ARG_H + 10)) {
        y += ARG_H + ARG_GAP;
      }
      const node: PlacedNode = {
        key: `argument:${arg.argument_id}`,
        kind: "argument",
        id: arg.argument_id,
        col: 1,
        x: COL_X[1],
        y,
        w: COL_W[1],
        h: ARG_H,
        arg,
      };
      nodes.push(node);
      nodeByKey.set(node.key, node);
      argY.set(arg.argument_id, y + ARG_H / 2);
    });

    // Visible premises filtered by user controls
    const visiblePremises = mapData.premises.filter((p) => {
      if (!showUnlinkedPremises && p.dependent_argument_ids.length === 0) return false;
      if (!typeFilters[p.premise_type]) return false;
      if (onlyFlaggedPremises && p.status === "active") return false;
      if (q && !matchesText(`${p.label} ${p.premise_id} ${p.premise_type}`)) return false;
      return true;
    });

    const barycenter = (p: ArgumentMapPremise): number => {
      const ys = p.dependent_argument_ids.map((id) => argY.get(id)).filter((v): v is number => v !== undefined);
      if (!ys.length) return 99999;
      return ys.reduce((s, v) => s + v, 0) / ys.length;
    };

    const col2Premises = visiblePremises
      .filter((p) => p.premise_type === "document" || p.premise_type === "evidence")
      .sort((a, b) => {
        if (a.premise_type !== b.premise_type) return a.premise_type === "document" ? -1 : 1;
        return barycenter(a) - barycenter(b) || a.label.localeCompare(b.label);
      });

    const col3Premises = visiblePremises
      .filter((p) => p.premise_type === "claim" || p.premise_type === "passage")
      .sort((a, b) => {
        const diff = barycenter(a) - barycenter(b);
        if (Math.abs(diff) > 1) return diff;
        if (a.premise_type !== b.premise_type) return a.premise_type === "claim" ? -1 : 1;
        return a.label.localeCompare(b.label);
      });

    const placePremiseCol = (list: ArgumentMapPremise[], col: 2 | 3) => {
      let y = PAD_TOP;
      for (const premise of list) {
        const node: PlacedNode = {
          key: `premise:${premise.premise_id}`,
          kind: "premise",
          id: premise.premise_id,
          col,
          x: COL_X[col],
          y,
          w: COL_W[col],
          h: PREM_H,
          premise,
        };
        nodes.push(node);
        nodeByKey.set(node.key, node);
        y += PREM_H + PREM_GAP;
      }
    };

    placePremiseCol(col2Premises, 2);
    placePremiseCol(col3Premises, 3);

    const visibleEdges = mapData.edges.filter((e) => {
      if (e.rel_type === "COUNTERS") {
        if (!showCounters) return false;
        return nodeByKey.has(`argument:${e.argument_id}`) && nodeByKey.has(`argument:${e.target_id}`);
      }
      if (!showReliesOn) return false;
      return nodeByKey.has(`argument:${e.argument_id}`) && nodeByKey.has(`premise:${e.target_id}`);
    });

    const maxBottom = nodes.reduce((m, n) => Math.max(m, n.y + n.h), 320);
    const width = COL_X[3] + COL_W[3] + PAD_RIGHT;
    const height = maxBottom + PAD_BOTTOM;

    const colLabels = [
      { col: 0, x: COL_X[0], w: COL_W[0], title: "Prosecution Arguments", count: pros.length },
      { col: 1, x: COL_X[1], w: COL_W[1], title: "Defence Arguments", count: orderedDefs.length },
      { col: 2, x: COL_X[2], w: COL_W[2], title: "Documents & Evidence", count: col2Premises.length },
      { col: 3, x: COL_X[3], w: COL_W[3], title: "Claims & Passages", count: col3Premises.length },
    ];

    return { nodes, nodeByKey, visibleEdges, width, height, colLabels };
  }, [mapData, search, typeFilters, showCounters, showReliesOn, onlyFlaggedPremises, showUnlinkedPremises]);

  const activeFocus = hovered ?? selected;

  const { focusNodeKeys, focusEdgeIds } = useMemo(() => {
    const nKeys = new Set<string>();
    const eIds = new Set<string>();
    if (!activeFocus) return { focusNodeKeys: nKeys, focusEdgeIds: eIds };
    const originKey = `${activeFocus.kind}:${activeFocus.id}`;
    nKeys.add(originKey);
    for (const e of layout.visibleEdges) {
      const srcKey = `argument:${e.argument_id}`;
      const dstKey = e.rel_type === "COUNTERS" ? `argument:${e.target_id}` : `premise:${e.target_id}`;
      if (srcKey === originKey || dstKey === originKey) {
        eIds.add(e.link_id);
        nKeys.add(srcKey);
        nKeys.add(dstKey);
      }
    }
    return { focusNodeKeys: nKeys, focusEdgeIds: eIds };
  }, [activeFocus, layout.visibleEdges]);

  const premiseById = useMemo(() => {
    const m = new Map<string, ArgumentMapPremise>();
    for (const p of mapData?.premises ?? []) m.set(p.premise_id, p);
    return m;
  }, [mapData]);

  const argById = useMemo(() => {
    const m = new Map<string, ArgumentMapArgument>();
    for (const a of mapData?.arguments ?? []) m.set(a.argument_id, a);
    return m;
  }, [mapData]);

  const selectedArg = selected?.kind === "argument" ? argById.get(selected.id) ?? null : null;
  const selectedArgDetail = selected?.kind === "argument" ? detailsById[selected.id] ?? null : null;
  const selectedPremise = selected?.kind === "premise" ? premiseById.get(selected.id) ?? null : null;

  const runPremiseAction = async (premise: ArgumentMapPremise, action: "exclude" | "dispute" | "restore") => {
    setActionBusy(true);
    setActionError(null);
    setActionNotice(null);
    try {
      const impact = await api<PremiseImpactResponse>("POST", `/cases/${caseId}/premises/${premise.premise_id}/${action}`, {
        premise_type: premise.premise_type,
        version_id: mapData?.version.version_id,
      });
      await fetchAll(versionId || undefined);
      setActionNotice(
        `${words(action)}d in ${impact.elapsed_ms.toFixed(0)} ms — ${impact.compromised_argument_ids.length} compromised, ${impact.weakened_argument_ids.length} weakened, ${impact.unaffected_argument_ids.length} unaffected.`,
      );
    } catch (err) {
      setActionError(err instanceof Error ? err.message : `Could not ${action} premise.`);
    } finally {
      setActionBusy(false);
    }
  };

  const runDecision = async (argumentId: string, decision: "accepted" | "rejected") => {
    setActionBusy(true);
    setActionError(null);
    setActionNotice(null);
    try {
      await api("POST", `/cases/${caseId}/arguments/${argumentId}/decision`, { decision });
      await fetchAll(versionId || undefined);
      setActionNotice(`Argument marked ${decision}.`);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not record decision.");
    } finally {
      setActionBusy(false);
    }
  };

  const handlePointerDown = (e: ReactPointerEvent<SVGSVGElement>) => {
    if ((e.target as Element).closest(".argmap-node")) return;
    dragRef.current = { x: e.clientX, y: e.clientY, px: pan.x, py: pan.y };
    setDragging(true);
    (e.currentTarget as Element).setPointerCapture(e.pointerId);
  };
  const handlePointerMove = (e: ReactPointerEvent<SVGSVGElement>) => {
    if (!dragRef.current) return;
    setPan({ x: dragRef.current.px + (e.clientX - dragRef.current.x), y: dragRef.current.py + (e.clientY - dragRef.current.y) });
  };
  const handlePointerUp = (e: ReactPointerEvent<SVGSVGElement>) => {
    if (!dragRef.current) return;
    const moved = Math.hypot(e.clientX - dragRef.current.x, e.clientY - dragRef.current.y);
    dragRef.current = null;
    setDragging(false);
    if (moved < 4) setSelected(null);
  };

  const toggleType = (t: PremiseType) => setTypeFilters((prev) => ({ ...prev, [t]: !prev[t] }));

  if (loading && !mapData) return <p className="muted">Loading argument map…</p>;
  if (loadError) return <Alert>{loadError}</Alert>;
  if (notFound || !mapData) {
    return <Empty>No argument map yet. Run case research to build the argument graph with nodes and edges.</Empty>;
  }

  const prosCount = mapData.arguments.filter((a) => a.side === "prosecution").length;
  const defCount = mapData.arguments.filter((a) => a.side === "defence").length;
  const linkedPremisesCount = mapData.premises.filter((p) => p.dependent_argument_ids.length > 0).length;

  return (
    <div className="argmap-wrap">
      <div className="argmap-stats" aria-label="Argument map summary">
        <div>
          <span className="argmap-stat-num">{prosCount} / {defCount}</span>
          <span className="argmap-stat-lbl">Prosecution / Defence</span>
        </div>
        <div>
          <span className="argmap-stat-num">{linkedPremisesCount}</span>
          <span className="argmap-stat-lbl">Linked premises</span>
        </div>
        <div>
          <span className="argmap-stat-num">{mapData.stats.edges}</span>
          <span className="argmap-stat-lbl">Graph edges</span>
        </div>
        <div>
          <span className="argmap-stat-num bad">{mapData.stats.excluded_premises}</span>
          <span className="argmap-stat-lbl">Excluded premises</span>
        </div>
        <div>
          <span className="argmap-stat-num warn">{mapData.stats.weakened}</span>
          <span className="argmap-stat-lbl">Weakened arguments</span>
        </div>
        <div>
          <span className="argmap-stat-num bad">{mapData.stats.compromised}</span>
          <span className="argmap-stat-lbl">Compromised</span>
        </div>
      </div>

      <div className="argmap-toolbar">
        <div className="argmap-filters" role="group" aria-label="Filter graph nodes and edges">
          {(["document", "evidence", "claim", "passage"] as PremiseType[]).map((t) => (
            <button
              key={t}
              type="button"
              className={`argmap-chip ${typeFilters[t] ? "on" : ""}`}
              aria-pressed={typeFilters[t]}
              onClick={() => toggleType(t)}
            >
              <span className="argmap-dot" style={{ background: premiseAccent(t) }} />
              {PREMISE_LABEL[t]}s
            </button>
          ))}
          <button
            type="button"
            className={`argmap-chip ${showCounters ? "on" : ""}`}
            aria-pressed={showCounters}
            onClick={() => setShowCounters((v) => !v)}
          >
            Counters edges
          </button>
          <button
            type="button"
            className={`argmap-chip ${showReliesOn ? "on" : ""}`}
            aria-pressed={showReliesOn}
            onClick={() => setShowReliesOn((v) => !v)}
          >
            Relies-on edges
          </button>
          <button
            type="button"
            className={`argmap-chip ${onlyFlaggedPremises ? "on warn" : ""}`}
            aria-pressed={onlyFlaggedPremises}
            onClick={() => setOnlyFlaggedPremises((v) => !v)}
          >
            Excluded / Disputed only
          </button>
          <button
            type="button"
            className={`argmap-chip ${showUnlinkedPremises ? "on" : ""}`}
            aria-pressed={showUnlinkedPremises}
            onClick={() => setShowUnlinkedPremises((v) => !v)}
          >
            Include unlinked ({mapData.premises.length - linkedPremisesCount})
          </button>
        </div>

        <div className="argmap-controls">
          <input
            type="search"
            className="argmap-search"
            placeholder="Filter premises…"
            aria-label="Filter premise nodes"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          {versions.length > 1 && (
            <select
              className="argmap-version"
              aria-label="Analysis version"
              value={versionId}
              onChange={(e) => {
                setSelected(null);
                setVersionId(e.target.value);
              }}
            >
              {versions.map((v) => (
                <option key={v.version_id} value={v.version_id}>
                  v{v.version_number} ({words(v.trigger_kind)})
                </option>
              ))}
            </select>
          )}
          <div className="argmap-zoom" role="group" aria-label="Graph zoom controls">
            <button type="button" className="quiet" onClick={() => setZoom((z) => Math.max(0.45, +(z - 0.15).toFixed(2)))} aria-label="Zoom out">
              −
            </button>
            <button type="button" className="quiet" onClick={() => { setZoom(1); setPan({ x: 0, y: 0 }); }}>
              {Math.round(zoom * 100)}%
            </button>
            <button type="button" className="quiet" onClick={() => setZoom((z) => Math.min(2, +(z + 0.15).toFixed(2)))} aria-label="Zoom in">
              +
            </button>
          </div>
        </div>
      </div>

      <div className="argmap-legend" aria-label="Legend">
        <span><i className="swatch" style={{ background: "#1f2fbf" }} /> Prosecution</span>
        <span><i className="swatch" style={{ background: "#b3141c" }} /> Defence</span>
        <span><i className="line-swatch counters" /> COUNTERS</span>
        <span><i className="line-swatch relies" /> RELIES_ON (solid essential)</span>
        <span><i className="line-swatch relies-opt" /> RELIES_ON (optional)</span>
        <span><i className="line-swatch excluded" /> Excluded premise link</span>
        <span className="muted">v{mapData.version.version_number} · Showing {layout.nodes.length} nodes &amp; {layout.visibleEdges.length} edges</span>
      </div>

      {actionError && <Alert>{actionError}</Alert>}
      {actionNotice && <Alert kind="ok">{actionNotice}</Alert>}

      <div className="argmap-split">
        <div
          className={`argmap-canvas ${fullPage ? "full" : ""} ${dragging ? "dragging" : ""}`}
          role="region"
          aria-label="Interactive argument map graph"
        >
          <svg
            width="100%"
            height="100%"
            viewBox={`0 0 ${layout.width} ${Math.max(layout.height, 420)}`}
            preserveAspectRatio="xMidYMin meet"
            onPointerDown={handlePointerDown}
            onPointerMove={handlePointerMove}
            onPointerUp={handlePointerUp}
            onPointerCancel={handlePointerUp}
          >
            <defs>
              <marker id="arrow-counters" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                <path d="M 0 1 L 10 5 L 0 9 z" fill="#b3141c" />
              </marker>
              <marker id="arrow-relies-active" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5.5" markerHeight="5.5" orient="auto-start-reverse">
                <path d="M 0 1 L 10 5 L 0 9 z" fill="#526096" />
              </marker>
              <marker id="arrow-relies-disputed" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5.5" markerHeight="5.5" orient="auto-start-reverse">
                <path d="M 0 1 L 10 5 L 0 9 z" fill="#8a4b00" />
              </marker>
              <marker id="arrow-relies-excluded" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5.5" markerHeight="5.5" orient="auto-start-reverse">
                <path d="M 0 1 L 10 5 L 0 9 z" fill="#b3141c" />
              </marker>
            </defs>

            <g transform={`translate(${pan.x} ${pan.y}) scale(${zoom})`}>
              {/* Column headings */}
              {layout.colLabels.map((c) => (
                <g key={c.col}>
                  <text x={c.x} y={28} fontSize="13" fontWeight="700" fill="#14161f">
                    {c.title}
                  </text>
                  <text x={c.x} y={45} fontSize="11.5" fill="#5a5f6e">
                    {c.count} {c.count === 1 ? "node" : "nodes"}
                  </text>
                  <line x1={c.x} y1={52} x2={c.x + c.w} y2={52} stroke="#d9dce3" strokeWidth="1.5" />
                </g>
              ))}

              {/* Edges layer */}
              <g className="argmap-edges">
                {layout.visibleEdges.map((e) => {
                  const from = layout.nodeByKey.get(`argument:${e.argument_id}`);
                  const to = layout.nodeByKey.get(e.rel_type === "COUNTERS" ? `argument:${e.target_id}` : `premise:${e.target_id}`);
                  if (!from || !to) return null;

                  const highlighted = activeFocus ? focusEdgeIds.has(e.link_id) : false;
                  const dimmed = activeFocus ? !highlighted : false;
                  const targetStatus = e.rel_type === "RELIES_ON" ? to.premise?.status ?? "active" : "active";

                  let stroke = "#526096";
                  let markerEnd = "url(#arrow-relies-active)";
                  let dash: string | undefined = e.is_essential ? undefined : "3 4";
                  if (e.rel_type === "COUNTERS") {
                    stroke = "#b3141c";
                    markerEnd = "url(#arrow-counters)";
                    dash = "6 4";
                  } else if (targetStatus === "excluded") {
                    stroke = "#b3141c";
                    markerEnd = "url(#arrow-relies-excluded)";
                  } else if (targetStatus === "disputed") {
                    stroke = "#8a4b00";
                    markerEnd = "url(#arrow-relies-disputed)";
                  }

                  const baseOpacity = e.rel_type === "COUNTERS" ? 0.72 : targetStatus !== "active" ? 0.75 : 0.4;
                  const opacity = highlighted ? 1 : dimmed ? 0.08 : baseOpacity;

                  return (
                    <path
                      key={e.link_id}
                      d={edgeCurve(from, to, e.rel_type)}
                      fill="none"
                      stroke={stroke}
                      strokeWidth={highlighted ? 2.5 : e.rel_type === "COUNTERS" ? 1.8 : 1.35}
                      strokeDasharray={dash}
                      markerEnd={markerEnd}
                      opacity={opacity}
                      style={{ transition: "opacity 120ms ease, stroke-width 120ms ease" }}
                    />
                  );
                })}
              </g>

              {/* Nodes layer */}
              <g className="argmap-nodes">
                {layout.nodes.map((n) => {
                  const isSelected = selected?.kind === n.kind && selected.id === n.id;
                  const inFocus = activeFocus ? focusNodeKeys.has(n.key) : true;
                  const opacity = inFocus ? 1 : 0.3;

                  if (n.kind === "argument" && n.arg) {
                    const a = n.arg;
                    const sideAccent = a.side === "prosecution" ? "#1f2fbf" : "#b3141c";
                    const titleLines = wrapLines(a.title, 31, 2);
                    const statusColor =
                      a.impact_status === "compromised" ? "#b3141c" : a.impact_status === "weakened" ? "#8a4b00" : "#1c6b3a";
                    return (
                      <g
                        key={n.key}
                        className="argmap-node"
                        role="button"
                        tabIndex={0}
                        aria-label={`${words(a.side)} argument: ${a.title}, ${words(a.impact_status)}`}
                        aria-pressed={isSelected}
                        opacity={opacity}
                        transform={`translate(${n.x} ${n.y})`}
                        onClick={(ev) => {
                          ev.stopPropagation();
                          setSelected({ kind: "argument", id: a.argument_id });
                          setActionNotice(null);
                          setActionError(null);
                        }}
                        onKeyDown={(ev) => {
                          if (ev.key === "Enter" || ev.key === " ") {
                            ev.preventDefault();
                            setSelected({ kind: "argument", id: a.argument_id });
                          }
                        }}
                        onMouseEnter={() => setHovered({ kind: "argument", id: a.argument_id })}
                        onMouseLeave={() => setHovered(null)}
                      >
                        <rect
                          width={n.w}
                          height={n.h}
                          rx={8}
                          fill={statusFill("argument", a.impact_status)}
                          stroke={statusStroke("argument", a.impact_status, isSelected)}
                          strokeWidth={isSelected ? 2.5 : 1.3}
                        />
                        <rect width={5} height={n.h} rx={2.5} fill={sideAccent} />
                        <text x={14} y={20} fontSize="10.5" fontWeight="700" fill={sideAccent}>
                          {sectionLabel(a.charged_section)} · {a.side === "prosecution" ? "PROSECUTION" : "DEFENCE"}
                        </text>
                        {titleLines.map((line, i) => (
                          <text key={i} x={14} y={40 + i * 16} fontSize="12.5" fontWeight="650" fill="#14161f">
                            {line}
                          </text>
                        ))}
                        <text x={14} y={n.h - 14} fontSize="10.8" fontWeight="600" fill={statusColor}>
                          {words(a.impact_status)} · {words(a.support_label)}
                        </text>
                        <text x={n.w - 12} y={n.h - 14} fontSize="10.5" fill="#5a5f6e" textAnchor="end">
                          {a.relies_on_premise_ids.length} prem
                        </text>
                      </g>
                    );
                  }

                  if (n.kind === "premise" && n.premise) {
                    const p = n.premise;
                    const accent = premiseAccent(p.premise_type);
                    const lines = wrapLines(p.label, 33, 1);
                    const pStatusColor =
                      p.status === "excluded" ? "#b3141c" : p.status === "disputed" ? "#8a4b00" : "#5a5f6e";
                    return (
                      <g
                        key={n.key}
                        className="argmap-node"
                        role="button"
                        tabIndex={0}
                        aria-label={`${PREMISE_LABEL[p.premise_type]} premise (${p.status}): ${p.label}`}
                        aria-pressed={isSelected}
                        opacity={opacity}
                        transform={`translate(${n.x} ${n.y})`}
                        onClick={(ev) => {
                          ev.stopPropagation();
                          setSelected({ kind: "premise", id: p.premise_id });
                          setActionNotice(null);
                          setActionError(null);
                        }}
                        onKeyDown={(ev) => {
                          if (ev.key === "Enter" || ev.key === " ") {
                            ev.preventDefault();
                            setSelected({ kind: "premise", id: p.premise_id });
                          }
                        }}
                        onMouseEnter={() => setHovered({ kind: "premise", id: p.premise_id })}
                        onMouseLeave={() => setHovered(null)}
                      >
                        <rect
                          width={n.w}
                          height={n.h}
                          rx={6}
                          fill={statusFill("premise", p.status)}
                          stroke={statusStroke("premise", p.status, isSelected)}
                          strokeWidth={isSelected ? 2.4 : 1.15}
                        />
                        <rect width={4} height={n.h} rx={2} fill={accent} />
                        <text x={12} y={18} fontSize="9.8" fontWeight="700" fill={accent}>
                          {PREMISE_LABEL[p.premise_type].toUpperCase()}
                        </text>
                        <text x={n.w - 10} y={18} fontSize="9.8" fontWeight="700" fill={pStatusColor} textAnchor="end">
                          {p.status === "active" ? `${p.dependent_argument_ids.length} arg${p.dependent_argument_ids.length === 1 ? "" : "s"}` : p.status.toUpperCase()}
                        </text>
                        <text x={12} y={37} fontSize="11.5" fill="#14161f">
                          {lines[0]}
                        </text>
                      </g>
                    );
                  }
                  return null;
                })}
              </g>
            </g>
          </svg>
        </div>

        <aside className="argmap-inspector" aria-label="Selected node details">
          {!selected && (
            <div className="argmap-empty-inspector">
              <h3>Inspect a node</h3>
              <p className="muted">
                Click any Prosecution, Defence, Document, Evidence, Claim, or Passage node to highlight its connected edges, read verified citations, or exclude/dispute premises.
              </p>
              <p className="muted">
                Drag the graph background to pan, and use the filter chips above to focus on specific premise types.
              </p>
            </div>
          )}

          {selectedArg && (
            <div>
              <div className="argmap-badge-row">
                <Tag tone={selectedArg.side === "prosecution" ? "plain" : "bad"}>{words(selectedArg.side)}</Tag>
                <Tag tone={IMPACT_TONE[selectedArg.impact_status]}>{words(selectedArg.impact_status)}</Tag>
                <Tag tone="plain">{sectionLabel(selectedArg.charged_section)}</Tag>
              </div>
              <h3 className="argmap-insp-title">{selectedArg.title}</h3>
              <p className="argmap-insp-summary">{selectedArg.summary}</p>
              <div className="argmap-kv">
                <span>Support: <strong>{words(selectedArg.support_label)}</strong></span>
                <span>Decision: <strong>{words(selectedArg.advocate_decision)}</strong></span>
              </div>

              {canDecide && caseStatus === "open" && (
                <div className="actions">
                  <button
                    type="button"
                    disabled={actionBusy}
                    onClick={() => void runDecision(selectedArg.argument_id, "accepted")}
                  >
                    Accept
                  </button>
                  <button
                    type="button"
                    className="danger"
                    disabled={actionBusy}
                    onClick={() => void runDecision(selectedArg.argument_id, "rejected")}
                  >
                    Reject
                  </button>
                </div>
              )}

              {selectedArgDetail?.latest_review && (
                <div className="argmap-box">
                  <h4>Critical review</h4>
                  <p>
                    <Tag tone={selectedArgDetail.latest_review.support_label === "supports" ? "good" : selectedArgDetail.latest_review.support_label === "partially_supports" ? "warn" : "bad"}>
                      {words(selectedArgDetail.latest_review.support_label)}
                    </Tag>{" "}
                    <span className="muted">{selectedArgDetail.latest_review.reviewer_model}</span>
                  </p>
                  {selectedArgDetail.latest_review.review_notes && (
                    <p>{selectedArgDetail.latest_review.review_notes}</p>
                  )}
                  {selectedArgDetail.latest_review.unsupported_assumptions.length > 0 && (
                    <>
                      <strong className="argmap-subhdr">Unsupported assumptions</strong>
                      <ul className="argmap-list">
                        {selectedArgDetail.latest_review.unsupported_assumptions.map((x, i) => (
                          <li key={i}>{formatReviewEntry(x)}</li>
                        ))}
                      </ul>
                    </>
                  )}
                  {selectedArgDetail.latest_review.unaddressed_contrary.length > 0 && (
                    <>
                      <strong className="argmap-subhdr">Unaddressed contrary authority</strong>
                      <ul className="argmap-list">
                        {selectedArgDetail.latest_review.unaddressed_contrary.map((x, i) => (
                          <li key={i}>{formatReviewEntry(x)}</li>
                        ))}
                      </ul>
                    </>
                  )}
                </div>
              )}

              {selectedArgDetail && selectedArgDetail.argument.claims.length > 0 && (
                <div className="argmap-box">
                  <h4>Verified claims &amp; citations ({selectedArgDetail.argument.claims.length})</h4>
                  <ul className="argmap-claims">
                    {selectedArgDetail.argument.claims.map((cl, idx) => (
                      <li key={idx}>
                        <div className="argmap-claim-text">{cl.claim_text}</div>
                        <small>{words(cl.support_label)} · {cl.verified_citations.length} verified citation{cl.verified_citations.length === 1 ? "" : "s"}</small>
                        {cl.verified_citations.map((ct, cIdx) => (
                          <blockquote key={cIdx} className="argmap-quote">
                            “{ct.quote}”
                            <cite>{ct.citation_display}</cite>
                          </blockquote>
                        ))}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {selectedArg.counters_argument_ids.length > 0 && (
                <div className="argmap-box">
                  <h4>Counters</h4>
                  <ul className="argmap-links">
                    {selectedArg.counters_argument_ids.map((tid) => {
                      const target = argById.get(tid);
                      return (
                        <li key={tid}>
                          <button type="button" className="link" onClick={() => setSelected({ kind: "argument", id: tid })}>
                            {target ? target.title : tid}
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              )}

              <div className="argmap-box">
                <h4>Relied-on premises ({selectedArg.relies_on_premise_ids.length})</h4>
                <ul className="argmap-links">
                  {selectedArg.relies_on_premise_ids.map((pid) => {
                    const p = premiseById.get(pid);
                    return (
                      <li key={pid}>
                        <button type="button" className="link" onClick={() => setSelected({ kind: "premise", id: pid })}>
                          {p ? `[${PREMISE_LABEL[p.premise_type]}] ${p.label}` : pid}
                        </button>
                        {p && p.status !== "active" && <Tag tone={PREMISE_TONE[p.status]}>{words(p.status)}</Tag>}
                      </li>
                    );
                  })}
                </ul>
              </div>
            </div>
          )}

          {selectedPremise && (
            <div>
              <div className="argmap-badge-row">
                <Tag tone="plain">{PREMISE_LABEL[selectedPremise.premise_type]}</Tag>
                <Tag tone={PREMISE_TONE[selectedPremise.status]}>{words(selectedPremise.status)}</Tag>
              </div>
              <h3 className="argmap-insp-title">{selectedPremise.label}</h3>
              <p className="muted argmap-id">{selectedPremise.premise_id}</p>
              {selectedPremise.note && <p>{selectedPremise.note}</p>}

              {canEdit && caseStatus === "open" && (
                <div className="actions">
                  {selectedPremise.status === "active" ? (
                    <>
                      <button
                        type="button"
                        className="danger"
                        disabled={actionBusy}
                        onClick={() => void runPremiseAction(selectedPremise, "exclude")}
                      >
                        Exclude premise
                      </button>
                      <button
                        type="button"
                        className="quiet"
                        disabled={actionBusy}
                        onClick={() => void runPremiseAction(selectedPremise, "dispute")}
                      >
                        Dispute premise
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      disabled={actionBusy}
                      onClick={() => void runPremiseAction(selectedPremise, "restore")}
                    >
                      Restore premise
                    </button>
                  )}
                </div>
              )}

              <div className="argmap-box">
                <h4>Dependent arguments ({selectedPremise.dependent_argument_ids.length})</h4>
                {selectedPremise.dependent_argument_ids.length === 0 ? (
                  <p className="muted">No arguments rely directly on this premise.</p>
                ) : (
                  <ul className="argmap-links">
                    {selectedPremise.dependent_argument_ids.map((aid) => {
                      const a = argById.get(aid);
                      return (
                        <li key={aid}>
                          <button type="button" className="link" onClick={() => setSelected({ kind: "argument", id: aid })}>
                            {a ? `[${words(a.side)}] ${a.title}` : aid}
                          </button>
                          {a && <Tag tone={IMPACT_TONE[a.impact_status]}>{words(a.impact_status)}</Tag>}
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
