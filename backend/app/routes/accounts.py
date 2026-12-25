"""Private student routes. Authentication is never required on public exploration routes."""

import sqlite3
import time
from contextlib import contextmanager
from functools import lru_cache

from fastapi import APIRouter, HTTPException, Request, Response

from backend.app.repositories import student
from backend.app.repositories.catalogue import CatalogueUnavailable
from backend.app.routes.careers import unavailable
from backend.app.routes.recommendations import skills
from backend.app.routes.resources import roadmap
from backend.app.schemas.accounts import (
    Career,
    Consent,
    Credentials,
    Item,
    Password,
    Progress,
    SaveRecommendation,
    SaveRoadmap,
)
from backend.app.schemas.profiles import StudentProfile

router = APIRouter(prefix="/account", tags=["account"])
COOKIE = "career_session"
PLAN_VERSION = "roadmap-v1"


def guard(request):
    if request.url.scheme != "https" and request.url.hostname not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }:
        raise HTTPException(403, "HTTPS required.")
    origin = request.headers.get("origin")
    if origin and origin not in request.app.state.settings.allowed_origins:
        raise HTTPException(403, "Untrusted origin.")
    if request.headers.get("x-student-request") != "1":
        raise HTTPException(403, "Missing application header.")


def token(request):
    return request.cookies.get(COOKIE, "")


@contextmanager
def private(request, storage=False, *, bootstrap=False):
    guard(request)
    if not token(request):
        raise HTTPException(401, "Sign in first.")
    csrf = None if bootstrap else request.headers.get("x-csrf-token", "")
    with student.transaction(request.app.state.settings.profile_db_path) as db:
        user, session = student.authenticate(db, token(request), csrf)
        if storage and not user.enabled():
            raise HTTPException(403, "Enable storage in your dashboard before saving.")
        yield user, session


@lru_cache(maxsize=1)
def passwords():
    from secrets import token_urlsafe

    from argon2 import PasswordHasher, Type

    hasher = PasswordHasher(type=Type.ID, memory_cost=65536, time_cost=3, parallelism=2)
    return hasher, hasher.hash(token_urlsafe(32))


def check_password(encoded, password):
    from argon2.exceptions import InvalidHashError, VerificationError

    hasher, dummy = passwords()
    try:
        return hasher.verify(encoded or dummy, password.get_secret_value()) and bool(encoded)
    except (VerificationError, InvalidHashError):
        return False


def limit(request):
    student.throttle(
        request.app.state.settings.profile_db_path,
        request.client.host if request.client else "local",
    )


def sign_in(payload, request, response, register):
    guard(request)
    limit(request)
    path = request.app.state.settings.profile_db_path
    name = payload.username.lower()
    if register:
        encoded = passwords()[0].hash(payload.password.get_secret_value())
    else:
        with student.transaction(path) as db:
            row = db.execute(
                "SELECT id,password_hash FROM students WHERE username=?", (name,)
            ).fetchone()
        if not check_password(row["password_hash"] if row else None, payload.password):
            raise HTTPException(401, "Invalid username or password.")
    with student.transaction(path) as db:
        if register:
            try:
                owner = db.execute(
                    "INSERT INTO students(username,password_hash,created) VALUES(?,?,?)",
                    (name, encoded, int(time.time())),
                ).lastrowid
            except sqlite3.IntegrityError:
                raise HTTPException(409, "Username unavailable.") from None
        else:
            owner = row["id"]
            if not db.execute("SELECT 1 FROM students WHERE id=?", (owner,)).fetchone():
                raise HTTPException(401, "Sign in again.")
        value = student.issue(db, owner, token(request))
    response.set_cookie(
        COOKIE,
        value,
        max_age=student.SESSION_SECONDS,
        path="/account",
        secure=request.url.scheme == "https",
        httponly=True,
        samesite="strict",
    )
    return {"signed_in": True}


@router.post("/register", status_code=201)
def register(payload: Credentials, request: Request, response: Response):
    return sign_in(payload, request, response, True)


@router.post("/login")
def login(payload: Credentials, request: Request, response: Response):
    return sign_in(payload, request, response, False)


def clear(response, request):
    response.delete_cookie(
        COOKIE,
        path="/account",
        secure=request.url.scheme == "https",
        httponly=True,
        samesite="strict",
    )


@router.post("/logout")
def logout(request: Request, response: Response):
    with private(request) as (user, session):
        user.execute("DELETE FROM sessions WHERE owner=? AND digest=?", session["digest"])
    clear(response, request)
    return {"signed_in": False}


@router.get("/session")
def session_status(request: Request):
    guard(request)
    if not token(request):
        return None
    with private(request, bootstrap=True) as (user, session):
        return {
            "username": session["username"],
            "csrf": session["csrf"],
            "storage": user.enabled(),
            "expires": session["expires"],
        }


@router.post("/delete")
def delete_account(payload: Password, request: Request, response: Response):
    with private(request) as (user, _):
        encoded = user.execute("SELECT password_hash FROM students WHERE id=?").fetchone()[0]
    limit(request)
    if not check_password(encoded, payload.password):
        raise HTTPException(403, "Incorrect password.")
    with private(request) as (user, _):
        user.execute("DELETE FROM students WHERE id=?")
    clear(response, request)
    return {"deleted": True}


@router.post("/consent")
def consent(payload: Consent, request: Request):
    with private(request) as (user, _):
        user.consent("storage", payload.enabled)
        if not payload.enabled:
            user.consent("feedback", False)
    return {"storage": payload.enabled}


@router.post("/profile")
def save_profile(payload: StudentProfile, request: Request):
    with private(request, True) as (user, _):
        user.save_profile(payload)
    return {"saved": True}


@router.post("/bookmark")
def bookmark(payload: Career, request: Request):
    with private(request, True) as (user, _):
        try:
            snapshot = request.app.state.catalogue.snapshot()
        except CatalogueUnavailable as exc:
            raise unavailable(exc) from exc
        for row in snapshot.summaries:
            if row.occupation_id == payload.occupation_id:
                user.save(
                    "bookmark",
                    row.occupation_id,
                    row.title,
                    "browse",
                    snapshot.source.release,
                    snapshot.generation,
                    {},
                )
                return {"saved": True}
        raise HTTPException(404, "Unknown career.")


@router.post("/recommendation")
def save_recommendation(payload: SaveRecommendation, request: Request):
    with private(request, True):
        pass
    data = skills(payload.profile, request)
    generation = data.generation
    for result in data.suggestions:
        if (
            result.occupation.occupation_id == payload.occupation_id
            and generation == payload.generation
        ):
            saved = result.model_dump(mode="json")
            saved["source"] = data.source.model_dump(mode="json")
            saved["attribution"] = data.attribution
            saved.update(checkpoint=data.checkpoint, candidates=data.candidates)
            with private(request, True) as (user, _):
                user.save(
                    "recommendation",
                    payload.occupation_id,
                    result.occupation.title,
                    payload.strategy,
                    data.method,
                    generation,
                    saved,
                )
            return {"saved": True}
    raise HTTPException(409, "Refresh recommendations before saving.")


@router.post("/roadmap")
def save_roadmap(payload: SaveRoadmap, request: Request):
    with private(request, True):
        pass
    plan = roadmap(request, payload.plan.occupation_id, payload.inputs)
    # A plan can consist of practice alone when no reviewed resource exists.
    useful = plan.steps or any(goal.practice for goal in plan.objectives)
    if not useful or plan != payload.plan:
        raise HTTPException(409, "Create a current roadmap with activities before saving.")
    with private(request, True) as (user, _):
        user.save(
            "roadmap",
            plan.occupation_id,
            plan.title,
            "standalone",
            PLAN_VERSION,
            plan.generation,
            plan.model_dump(mode="json", exclude={"persisted"}),
        )
    return {"saved": True}


@router.post("/progress")
def progress(payload: Progress, request: Request):
    with private(request, True) as (user, _):
        user.update_progress(payload)
    return {"saved": True}


@router.post("/remove")
def remove(payload: Item, request: Request):
    with private(request) as (user, _):
        user.item(payload.item)
        user.execute("DELETE FROM saved WHERE owner=? AND id=?", payload.item)
    return {"removed": True}


def mark_stale(items, repository):
    from backend.app.services import resource_matcher

    plans = [item for item in items if item["kind"] == "roadmap"]
    if not plans:
        return
    try:
        snapshot = repository.snapshot()
        resources = resource_matcher.current_catalogue(snapshot)
    except (CatalogueUnavailable, OSError, ValueError):
        for plan in plans:
            plan["outdated"] = True
        return
    now = resource_matcher.utc_now()
    for plan in plans:
        plan["outdated"] = (
            plan["version"] != PLAN_VERSION or plan["generation"] != snapshot.generation
        )
        for step in plan["payload"]["steps"]:
            resource = resources.get(step["resource"]["id"])
            if (
                not resource
                or not resource_matcher.is_current(resource, now)
                or resource.model_dump(mode="json") != step["resource"]
            ):
                plan["outdated"] = True


@router.get("/dashboard")
def dashboard(request: Request):
    with private(request) as (user, _):
        profile = user.profile()
        items = user.items()
    mark_stale(items, request.app.state.catalogue)
    return {"profile": profile, "items": items}
