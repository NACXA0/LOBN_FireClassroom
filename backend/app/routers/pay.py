from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db import get_session
from app.models import PaymentAttempt, ProductOrder
from app.services.payments import get_payment_port
from app.services import shop as shop_svc

router = APIRouter(prefix="/api/pay", tags=["支付"])


@router.post("/notify/wechat")
async def wechat_pay_notify(request: Request, session: AsyncSession = Depends(get_session)):
    body = await request.body()
    headers = {k: v for k, v in request.headers.items()}
    port = get_payment_port()
    try:
        result = await port.handle_notify(headers, body)
    except Exception:
        return JSONResponse({"code": "FAIL", "message": "失败"}, status_code=400)
    if not result.success or not result.out_trade_no:
        return JSONResponse({"code": "FAIL", "message": "未支付"}, status_code=400)

    attempt = (
        await session.exec(
            select(PaymentAttempt).where(PaymentAttempt.out_trade_no == result.out_trade_no)
        )
    ).first()
    order = None
    if attempt:
        order = await session.get(ProductOrder, attempt.order_id)
        attempt.status = "paid"
    if order is None:
        order = (
            await session.exec(
                select(ProductOrder).where(ProductOrder.wx_out_trade_no == result.out_trade_no)
            )
        ).first()
    if order is None:
        return JSONResponse({"code": "FAIL", "message": "订单不存在"}, status_code=404)

    await shop_svc.mark_order_paid(
        session,
        order,
        transaction_id=result.transaction_id,
        out_trade_no=result.out_trade_no,
    )
    await session.commit()
    return {"code": "SUCCESS", "message": "成功"}
