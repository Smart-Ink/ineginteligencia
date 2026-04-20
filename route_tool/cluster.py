"""Compact cluster selection for micro-routes in Chihuahua."""

from __future__ import annotations

from dataclasses import replace
import math
from typing import Any

from denue_tool.models import CityRoutingRules, SalesCandidate


def select_compact_cluster(
    candidates: list[SalesCandidate],
    *,
    pick: int,
    rules: CityRoutingRules,
) -> tuple[list[SalesCandidate], dict[str, Any]]:
    """Select a compact micro-cluster of candidates for field visits."""

    if not candidates:
        return [], {
            "cluster_radius_km": 0.0,
            "far_candidates_avoided": 0,
            "warnings": ["No hubo candidatos para formar una micro-ruta."],
        }

    geo_candidates = [
        candidate
        for candidate in candidates
        if candidate.record.latitude is not None and candidate.record.longitude is not None
    ]
    if not geo_candidates:
        return candidates[:pick], {
            "cluster_radius_km": 0.0,
            "far_candidates_avoided": 0,
            "warnings": ["Los negocios no traen coordenadas suficientes; se conservó el ranking comercial sin cluster geográfico."],
        }

    seed_pool = geo_candidates[: max(8, pick * 3)]
    best_cluster: list[SalesCandidate] = []
    best_meta: dict[str, Any] | None = None

    for seed in seed_pool:
        cluster, meta = _build_cluster_from_seed(seed, geo_candidates, pick, rules)
        if not cluster:
            continue

        cluster_score = meta["cluster_score"]
        sufficiency = 1 if len(cluster) >= min(pick, len(geo_candidates)) else 0
        ranking_key = (sufficiency, len(cluster), cluster_score)
        if best_meta is None or ranking_key > best_meta["ranking_key"]:
            meta["ranking_key"] = ranking_key
            best_cluster = cluster
            best_meta = meta

    if best_meta is None:
        return candidates[:pick], {
            "cluster_radius_km": 0.0,
            "far_candidates_avoided": 0,
            "warnings": ["No se pudo formar un cluster con coordenadas; se devolvió el ranking comercial base."],
        }
    return best_cluster, best_meta


def _build_cluster_from_seed(
    seed: SalesCandidate,
    candidates: list[SalesCandidate],
    pick: int,
    rules: CityRoutingRules,
) -> tuple[list[SalesCandidate], dict[str, Any]]:
    """Build and score a candidate cluster from a single seed business."""

    nearby: list[SalesCandidate] = []
    spillover: list[SalesCandidate] = []
    far_candidates_avoided = 0

    for candidate in candidates:
        if candidate.identity_key == seed.identity_key:
            seeded = replace(
                candidate,
                distance_from_seed_km=0.0,
                compactness_score=0.0,
                score=round(candidate.base_score, 2),
            )
            nearby.append(seeded)
            continue

        distance_km = _distance_km(seed, candidate)
        penalty = _distance_penalty(distance_km, rules)
        adjusted = replace(
            candidate,
            distance_from_seed_km=round(distance_km, 2),
            compactness_score=round(-penalty, 2),
            score=round(candidate.base_score - penalty, 2),
        )

        if distance_km <= rules.soft_max_radius_km:
            nearby.append(adjusted)
        elif distance_km <= rules.far_jump_km:
            spillover.append(adjusted)
        else:
            far_candidates_avoided += 1

    nearby.sort(key=lambda candidate: candidate.score, reverse=True)
    spillover.sort(key=lambda candidate: candidate.score, reverse=True)

    selected = nearby[:pick]
    used_spillover = False
    if len(selected) < pick:
        needed = pick - len(selected)
        selected.extend(spillover[:needed])
        used_spillover = needed > 0 and len(spillover) > 0

    cluster_radius = max((candidate.distance_from_seed_km or 0.0) for candidate in selected) if selected else 0.0
    dispersion_penalty = max(0.0, cluster_radius - rules.ideal_radius_km) * 5
    cluster_score = round(sum(candidate.score for candidate in selected) - dispersion_penalty, 2)
    warnings: list[str] = []
    if used_spillover:
        warnings.append("Se agregó al menos una parada fuera del radio ideal para completar la micro-ruta.")

    return selected, {
        "seed_name": seed.business_name,
        "cluster_radius_km": round(cluster_radius, 2),
        "cluster_score": cluster_score,
        "far_candidates_avoided": far_candidates_avoided,
        "used_spillover": used_spillover,
        "warnings": warnings,
    }


def _distance_penalty(distance_km: float, rules: CityRoutingRules) -> float:
    """Translate straight-line distance into a route compactness penalty."""

    if distance_km <= 1.5:
        return 0.0
    if distance_km <= rules.ideal_radius_km:
        return 4.0
    if distance_km <= rules.soft_max_radius_km:
        return 12.0
    if distance_km <= rules.far_jump_km:
        return 25.0
    return 60.0


def _distance_km(candidate_a: SalesCandidate, candidate_b: SalesCandidate) -> float:
    """Estimate straight-line distance between two candidates."""

    lat_a = candidate_a.record.latitude
    lon_a = candidate_a.record.longitude
    lat_b = candidate_b.record.latitude
    lon_b = candidate_b.record.longitude
    if lat_a is None or lon_a is None or lat_b is None or lon_b is None:
        return math.inf

    radius = 6371.0
    phi_a = math.radians(lat_a)
    phi_b = math.radians(lat_b)
    d_phi = math.radians(lat_b - lat_a)
    d_lambda = math.radians(lon_b - lon_a)
    value = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi_a) * math.cos(phi_b) * math.sin(d_lambda / 2) ** 2
    )
    return 2 * radius * math.asin(math.sqrt(value))
