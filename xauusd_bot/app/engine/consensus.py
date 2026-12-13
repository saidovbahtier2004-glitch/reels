"""AI Consensus Engine.

Combines the 20 strategy results into ONE decision:
* strategies are grouped into independent groups (trend, momentum, structure, zones,
  volatility, price_action); correlated strategies inside a group are aggregated first,
  so every group counts as ONE independent confirmation,
* votes are weighted by historical backtest statistics (shrunk for small samples),
* conflicting BUY/SELL evidence -> NO TRADE,
* a signal needs >= min_groups confirming groups AND score >= min_score.

The 0..100 score is a QUALITY score, not a probability of profit. Real reliability is
reported separately from backtest / live statistics.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.core.context import MarketContext
from app.core.models import GROUPS, ConsensusResult, Direction, StrategyResult
from app.engine.stats import StatsStore
from app.strategies.s20_mtf_confirmation import tf_bias


@dataclass
class ConsensusConfig:
    min_groups: int = 4
    min_score: float = 80.0
    group_agreement: float = 0.6       # inside a group, |net| / total must reach this to count
    max_opposition: float = 0.35       # opposing weighted evidence share -> NO TRADE
    max_opposing_groups: int = 1
    block_if_htf_opposed: bool = True  # H1 AND H4 both against -> NO TRADE
    require_htf_alignment: bool = False  # stricter: H1 must agree and H4 must not oppose


def htf_bias(ctx: MarketContext) -> dict[str, int]:
    return {t: tf_bias(ctx.tf(t)) for t in ("H4", "H1")}


class ConsensusEngine:
    def __init__(self, stats: StatsStore | None = None, cfg: ConsensusConfig | None = None):
        self.stats = stats or StatsStore()
        self.cfg = cfg or ConsensusConfig()

    def evaluate(self, ctx: MarketContext | None, results: list[StrategyResult], keys: list[str],
                 htf: dict[str, int] | None = None) -> ConsensusResult:
        cfg = self.cfg
        valid = [(k, r) for k, r in zip(keys, results) if r.valid]
        active = [(k, r) for k, r in valid if r.direction != Direction.NEUTRAL]
        for k, r in valid:
            st = self.stats.get(k)
            r.reliability = st.to_dict()
        reasons: list[str] = []
        if htf is None:
            htf = htf_bias(ctx)
        htf_txt = {t: {1: "BULLISH", -1: "BEARISH", 0: "RANGE"}[v] for t, v in htf.items()}

        # ---- per-group aggregation
        gdir: dict[str, int] = {}
        gpow: dict[str, float] = {}
        for g in GROUPS:
            mem = [(k, r) for k, r in active if r.group == g]
            if not mem:
                gdir[g] = 0
                continue
            net = sum(self.stats.get(k).weight * r.strength * int(r.direction) for k, r in mem)
            tot = sum(self.stats.get(k).weight * r.strength for k, r in mem)
            agree = net / tot if tot else 0.0
            gdir[g] = (1 if agree > 0 else -1) if abs(agree) >= cfg.group_agreement else 0
            gpow[g] = abs(net) / max(1e-9, sum(self.stats.get(k).weight for k, r in mem))
        total_pow = sum(gpow.get(g, 0) * gdir[g] for g in GROUPS)
        d = 1 if total_pow > 0 else -1 if total_pow < 0 else 0

        def empty(reason: str) -> ConsensusResult:
            return ConsensusResult(Direction.NEUTRAL, 0.0, [], [], 0, 0, len(valid), len(results), {},
                                   "NO_TRADE", [reason], results, htf_txt)

        if len(valid) < len(results) * 0.75:
            return empty(f"only {len(valid)}/{len(results)} strategies have enough valid data")
        if d == 0:
            return empty("no directional consensus")

        conf_groups = [g for g in GROUPS if gdir[g] == d]
        opp_groups = [g for g in GROUPS if gdir[g] == -d]
        agreeing = [(k, r) for k, r in active if int(r.direction) == d]
        opposing = [(k, r) for k, r in active if int(r.direction) == -d]
        w_ag = sum(self.stats.get(k).weight * r.strength for k, r in agreeing)
        w_op = sum(self.stats.get(k).weight * r.strength for k, r in opposing)
        net = (w_ag - w_op) / max(1e-9, w_ag + w_op)
        opp_share = w_op / max(1e-9, w_ag + w_op)
        wsum = sum(self.stats.get(k).weight for k, _ in agreeing)
        mean_strength = sum(self.stats.get(k).weight * r.strength for k, r in agreeing) / max(1e-9, wsum)
        reliab = sum(self.stats.get(k).weight * self.stats.get(k).reliability for k, _ in agreeing) / max(1e-9, wsum)
        htf_pts = sum(5.0 if v == d else 2.0 if v == 0 else 0.0 for v in htf.values())

        comp = {
            "breadth": 30.0 * min(1.0, len(conf_groups) / 5.0),
            "agreement": 30.0 * max(0.0, net),
            "strength": 20.0 * mean_strength,
            "htf_alignment": htf_pts,
            "reliability": 10.0 * reliab,
        }
        score = round(sum(comp.values()), 1)

        if len(conf_groups) < cfg.min_groups:
            reasons.append(f"only {len(conf_groups)} independent groups confirm (need {cfg.min_groups})")
        if score < cfg.min_score:
            reasons.append(f"score {score:.0f} < {cfg.min_score:.0f}")
        if opp_share > cfg.max_opposition:
            reasons.append(f"conflicting signals: {opp_share:.0%} of evidence is opposite")
        if len(opp_groups) > cfg.max_opposing_groups:
            reasons.append(f"{len(opp_groups)} groups point the other way ({', '.join(opp_groups)})")
        if cfg.block_if_htf_opposed and htf["H4"] == -d and htf["H1"] == -d:
            reasons.append("H1 and H4 trend both against the signal")
        if cfg.require_htf_alignment and (htf["H1"] != d or htf["H4"] == -d):
            reasons.append("signal not aligned with H1/H4 trend")

        return ConsensusResult(
            direction=Direction(d), score=score, groups_confirmed=conf_groups, groups_opposed=opp_groups,
            strategies_confirmed=len(agreeing), strategies_opposed=len(opposing), strategies_valid=len(valid),
            strategies_total=len(results), components={k: round(v, 2) for k, v in comp.items()},
            decision="NO_TRADE" if reasons else "SIGNAL", reasons=reasons, results=results, htf_trend=htf_txt)
