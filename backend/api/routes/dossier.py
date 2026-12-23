"""GET /api/dossier/{kind}/{id}?lang=en|ta&format=html|pdf (backend/backendDocs/04 § 4, specs/dossier.md)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse

from api.deps import state, store
from api.dossier import PdfUnavailable, cache_key, html_to_pdf, render_html
from api.http import ApiError, not_found
from api.routes.live import _probe_model
from api.routes.read import _with_status, review_of

router = APIRouter(prefix="/api")


def _context(request: Request, kind: str, item_id: str, lang: str) -> dict:
    st = store(request)
    ctx: dict = {"item_id": item_id, "gold_version": st.version()}
    if kind == "observation":
        obs = st.get_observation(item_id) or state(request).live(item_id)
        if obs is None:
            raise not_found("Observation", item_id)
        rv = review_of(request, item_id)
        if rv:
            obs = {**obs, "review": rv}
        ex = obs["explanation"]
        ctx.update(
            obs=obs,
            site_name=next((s["name"] for s in st.sites() if s["id"] == obs["site_id"]), obs["site_id"]),
            species_names={s["key"]: s["common"] for s in st.species()},
            summary_text=ex.get("ta") if lang == "ta" and ex.get("ta") else ex["en"],
            licences=st.licences([item_id]),
        )
    elif kind == "cluster":
        c = st.get_cluster(item_id)
        if c is None:
            raise not_found("Cluster", item_id)
        c = _with_status(request, c)
        ctx.update(cluster=c, licences=st.licences([e["id"] for e in c["exemplars"][:8]]))
    else:
        p = state(request).probe(item_id)
        if not p:
            raise not_found("Probe", item_id)
        dets = state(request).detections(item_id)
        summ = {s["id"]: s for s in st.summaries_for([o for o, _ in dets])}
        detections = [{"obs": summ[o], "score": sc} for o, sc in dets if o in summ]
        by_site: dict[str, int] = {}
        for d in detections:
            by_site[d["obs"]["site_id"]] = by_site.get(d["obs"]["site_id"], 0) + 1
        ctx.update(
            probe=_probe_model(p),
            detections=detections,
            by_site=[{"site_id": k, "count": v} for k, v in sorted(by_site.items())],
            licences={},
        )
    return ctx


@router.get("/dossier/{kind}/{item_id}", include_in_schema=True)
def dossier(
    request: Request,
    kind: Literal["observation", "cluster", "probe"],
    item_id: str,
    lang: Literal["en", "ta"] = "en",
    format: Literal["html", "pdf"] = "html",  # noqa: A002  (public query name from the contract)
):
    ctx = _context(request, kind, item_id, lang)
    if format == "html":
        return HTMLResponse(render_html(kind, ctx, lang), headers={"Cache-Control": "no-cache"})
    s = request.app.state.settings
    review = (ctx.get("obs") or {}).get("review") or (ctx.get("cluster") or {}).get("status")
    out = s.path(s.paths.cache) / "dossier" / f"{cache_key(kind, item_id, lang, ctx['gold_version'], review)}.pdf"
    if not out.exists():
        from api.main import media_dir  # local import: api.main imports this router

        # media straight from disk: the PDF never depends on the server's own address being reachable
        media_uri = media_dir(s).resolve().as_uri().rstrip("/") + "/"
        html = render_html(kind, ctx, lang).replace('src="/media/', f'src="{media_uri}')
        try:
            html_to_pdf(html, out, s.chromium)
        except PdfUnavailable as e:
            raise ApiError(501, f"{e}. The HTML version prints to PDF from the browser.", code="pdf_unavailable") from e
    return FileResponse(out, media_type="application/pdf", filename=f"dossier_{kind}_{item_id}_{lang}.pdf")
