"""Human-readable explanations for sales candidates and compact routes."""

from __future__ import annotations

from denue_tool.models import AppProfile, PitchRecommendation, SalesCandidate


def build_candidate_reason(
    *,
    business_name: str,
    sector_name: str | None,
    query: str,
    is_smb: bool,
    has_phone: bool,
    has_address: bool,
) -> str:
    """Explain why a business is a practical field-sales candidate."""

    reasons = [f"{business_name} aparece en DENUE para '{query}'"]
    if sector_name:
        reasons.append(f"cae dentro del sector {sector_name}")
    if is_smb:
        reasons.append("parece un negocio pequeño o de mostrador")
    if has_phone:
        reasons.append("ya tiene teléfono público para seguimiento")
    if has_address:
        reasons.append("la dirección está lo bastante clara para visita en campo")
    return ". ".join(reasons) + "."


def build_app_fit_reason(
    *,
    app_profile: AppProfile | None,
    pitch: PitchRecommendation,
    matched_signals: list[str],
) -> str:
    """Explain why an app is the first pitch choice."""

    if pitch.mode == "manual_review":
        return pitch.reason
    signals_text = ", ".join(matched_signals[:3]) if matched_signals else "el giro y la operación del negocio"
    return (
        f"{pitch.app_name} se recomienda primero porque encaja con {signals_text}. "
        f"{app_profile.why_it_matters if app_profile is not None else pitch.reason}"
    )


def build_route_explanation(
    *,
    stops: list[SalesCandidate],
    estimated_route_span_km: float,
    ideal_radius_km: float,
    soft_max_radius_km: float,
    origin_label: str | None,
    used_origin_coordinates: bool,
    far_candidates_avoided: int,
    warnings: list[str],
) -> str:
    """Explain why the route was assembled in a particular way."""

    pieces: list[str] = []
    if origin_label and used_origin_coordinates:
        pieces.append(f"La ruta se acomodó arrancando cerca del origen dado: {origin_label}.")
    elif origin_label:
        pieces.append(
            f"El origen '{origin_label}' se usa en el link de Google Maps, "
            "pero el orden se decidió por compactación porque no hubo coordenadas del origen."
        )
    else:
        pieces.append("La primera parada se eligió dentro del mismo cluster para minimizar saltos largos.")

    if estimated_route_span_km <= ideal_radius_km:
        pieces.append(f"La micro-ruta quedó muy compacta, con un tramo estimado total de ~{estimated_route_span_km:.1f} km.")
    elif estimated_route_span_km <= soft_max_radius_km:
        pieces.append(
            f"La ruta sigue siendo razonable para Chihuahua capital, con ~{estimated_route_span_km:.1f} km estimados."
        )
    else:
        pieces.append(
            f"La ruta se pudo cerrar, pero ya cae en una dispersión mayor a la ideal (~{estimated_route_span_km:.1f} km estimados)."
        )

    if far_candidates_avoided > 0:
        pieces.append(
            f"Se dejaron fuera {far_candidates_avoided} opciones más lejanas para evitar brincos innecesarios dentro de la ciudad."
        )

    if stops:
        top_apps = ", ".join(dict.fromkeys(stop.recommended_app for stop in stops if stop.recommended_app))
        if top_apps:
            pieces.append(f"El cluster prioriza negocios donde el primer pitch sugerido es: {top_apps}.")

    if warnings:
        pieces.extend(warnings)
    return " ".join(pieces)
