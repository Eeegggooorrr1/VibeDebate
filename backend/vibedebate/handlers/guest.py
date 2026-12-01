from ipaddress import IPv4Address, IPv6Address, ip_address, ip_network

from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Request, Response

from vibedebate.schemas.requests.guest import GuestReplyRequest
from vibedebate.schemas.responses.guest import GuestReplyResponse
from vibedebate.services.guest.service import GuestDebateService

router = APIRouter(
    prefix="/api/v1/guest/debate", route_class=DishkaRoute, tags=["guest"]
)


def guest_identity(request: Request) -> str:
    try:
        address = ip_address(request.client.host) if request.client else None
    except ValueError:
        return "unknown"
    if isinstance(address, IPv6Address):
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        return str(ip_network((address, 64), strict=False))
    return str(address) if isinstance(address, IPv4Address) else "unknown"


@router.get("/challenge")
async def challenge(
    request: Request,
    response: Response,
    service: FromDishka[GuestDebateService],
) -> dict:
    response.headers["Cache-Control"] = "no-store"
    challenge = await service.issue_challenge(guest_identity(request))
    return challenge.to_dict()


@router.post("/reply")
async def reply(
    request: Request,
    body: GuestReplyRequest,
    service: FromDishka[GuestDebateService],
) -> GuestReplyResponse:
    return GuestReplyResponse(
        reply=await service.reply(
            guest_identity(request), body.question, body.argument, body.proof
        )
    )
