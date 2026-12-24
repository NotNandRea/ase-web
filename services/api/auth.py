"""Authentication utilities for the ASE Web API"""

import os
import uuid
import jwt

from fastapi import Request
from sqlalchemy.orm import Session

from ase_studio import backend
import dao

DEV_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000000")

AUTH_MODE = os.environ.get("AUTH_MODE", "dev")
OIDC_ISSUER = os.environ.get("OIDC_ISSUER", "") # endpoint of the realm, example: https://auth.example.com/realms/ase
OIDC_AUDIENCE = os.environ.get("OIDC_AUDIENCE", "") # name of the keycloak client, example: ase-web-api

# Keycloak public keys downloaded at the first login then cached (not used in dev mode)
jwks_client = None
if AUTH_MODE == "oidc":
    if OIDC_ISSUER == "" or OIDC_AUDIENCE == "":
        raise RuntimeError("AUTH_MODE=oidc needs OIDC_ISSUER and OIDC_AUDIENCE")
    jwks_client = jwt.PyJWKClient(OIDC_ISSUER + "/protocol/openid-connect/certs")

# Cookies created by Envoy at the login
# IMPORTANT: they all end with the same suffix
ENVOY_COOKIES = ["IdToken-", "AccessToken-", "RefreshToken-", "OauthHMAC-", "OauthExpires-"]


def verified_claims(request: Request) -> dict:
    """Returns the content of the ID token after checking signature, issuer, audience and expiry"""
    token = None
    for name in request.cookies:
        if name.startswith("IdToken-"): # Envoy adds a suffix
            token = request.cookies[name]
    if token is None:
        backend.fail("Not authenticated.", 401)
    try:
        signing_key = jwks_client.get_signing_key_from_jwt(token) # chooses the right public key from the JWKS based on the token's kid
        return jwt.decode( # performs signature verification, issuer and audience checks, and expiry check
            token,
            signing_key.key,
            algorithms=["RS256"], # what algorithm was used to sign the token, Keycloak uses RS256
            audience=OIDC_AUDIENCE,
            issuer=OIDC_ISSUER,
            leeway=10, # seconds of tolerance on the expiry
            options={"require": ["exp", "sub"]}, # require the token to have an expiry and a subject
        )
    except:
        backend.fail("Not authenticated.", 401)

def current_user(request: Request) -> uuid.UUID:
    """Returns the ID of the user making the request, creating the user at the first login"""
    if AUTH_MODE == "dev":
        return DEV_USER_ID

    claims = verified_claims(request)
    user_id = uuid.UUID(claims["sub"])
    student_id = claims.get("preferred_username", "")
    name = claims.get("given_name", "")
    last_name = claims.get("family_name", "")
    if student_id == "" or name == "" or last_name == "":
        backend.fail("Your profile has no student ID, name or last name.", 403)

    with Session(dao.engine) as session, session.begin():
        if dao.get_user(session, user_id) is None:
            dao.create_user(session, user_id, student_id, name, last_name)
    return user_id


def logout_data(request: Request) -> tuple[str, list[str]]:
    """Returns the Keycloak logout URL and the names of the Envoy cookies to delete"""
    
    id_cookie = None
    
    # scans every cookie to find the one that starts with "IdToken-" in order to get the suffix
    for name in request.cookies:
        if name.startswith("IdToken-"):
            id_cookie = name
    if id_cookie is None:
        backend.fail("Not authenticated.", 401)

    token = request.cookies[id_cookie] # with this Keycloak logs out without asking for confirmation
    logout_url = OIDC_ISSUER + "/protocol/openid-connect/logout?id_token_hint=" + token

    # actually extract the suffix (common for every cookie)
    suffix = id_cookie.removeprefix("IdToken-")
    cookie_names = []
    # build the list of the names of the cookies to delete
    for prefix in ENVOY_COOKIES:
        cookie_names.append(prefix + suffix)
    return logout_url, cookie_names