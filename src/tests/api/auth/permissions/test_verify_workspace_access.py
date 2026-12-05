import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from erp.api.auth.permissions import verify_workspace_access
from erp.api.pricing.exceptions import ActiveSubscriptionNotFoundError
from erp.api.pricing.models import PricingPlan, PricingSubscription
from erp.api.workspace_user.models import WorkspaceUser


@pytest.mark.asyncio
async def test_verify_workspace_access_requires_active_subscription(
    request_factory,
    seed_workspace,
    active_workspace_user,
    db_session: AsyncSession,
):
    request = request_factory()

    with pytest.raises(ActiveSubscriptionNotFoundError):
        await verify_workspace_access(
            request=request,
            workspace_id=seed_workspace,
            workspace_user=active_workspace_user,
            db=db_session,
        )

    assert not hasattr(request.state, "workspace_user")
    assert not hasattr(request.state, "subscription_id")


@pytest.mark.asyncio
async def test_verify_workspace_access_rejects_inactive_subscription(
    request_factory,
    seed_workspace,
    active_workspace_user,
    pricing_plan: PricingPlan,
    db_session: AsyncSession,
):
    subscription = PricingSubscription(
        id=uuid.uuid4(),
        workspace_id=seed_workspace,
        plan_id=pricing_plan.id,
        is_active=False,
    )
    db_session.add(subscription)
    await db_session.commit()

    request = request_factory()

    with pytest.raises(ActiveSubscriptionNotFoundError):
        await verify_workspace_access(
            request=request,
            workspace_id=seed_workspace,
            workspace_user=active_workspace_user,
            db=db_session,
        )

    assert not hasattr(request.state, "workspace_user")
    assert not hasattr(request.state, "subscription_id")


@pytest.mark.asyncio
async def test_verify_workspace_access_sets_request_state(
    request_factory,
    seed_workspace,
    active_workspace_user: WorkspaceUser,
    active_subscription: PricingSubscription,
    db_session: AsyncSession,
):
    request = request_factory()

    result = await verify_workspace_access(
        request=request,
        workspace_id=seed_workspace,
        workspace_user=active_workspace_user,
        db=db_session,
    )

    assert result is active_workspace_user
    assert request.state.workspace_user is active_workspace_user
    assert request.state.subscription_id == active_subscription.plan_id


@pytest.mark.asyncio
async def test_verify_workspace_access_rejects_subscription_from_another_workspace(
    request_factory,
    seed_workspace,
    alt_workspace,
    active_workspace_user: WorkspaceUser,
    active_subscription: PricingSubscription,
    db_session: AsyncSession,
):
    request = request_factory()

    with pytest.raises(ActiveSubscriptionNotFoundError):
        await verify_workspace_access(
            request=request,
            workspace_id=alt_workspace,
            workspace_user=active_workspace_user,
            db=db_session,
        )

    assert active_subscription.workspace_id == seed_workspace
    assert not hasattr(request.state, "workspace_user")
    assert not hasattr(request.state, "subscription_id")
