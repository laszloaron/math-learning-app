"""`/api/me`, `/api/models`, `/api/llm/status` (architecture.md §5, §6; US-39, US-43 - US-46)."""

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import Container, CurrentUser, clear_session_cookie, current_user
from app.api.schemas.account import (
    ApiKeyIn,
    DeleteAccountIn,
    KeyOut,
    LLMStatusOut,
    ModelsOut,
    SettingsIn,
    SettingsOut,
)

router = APIRouter(tags=["account"], dependencies=[Depends(current_user)])


@router.put("/me/api-key")
async def save_api_key(body: ApiKeyIn, user: CurrentUser, container: Container) -> KeyOut:
    """The key is checked with one cheap call before it is stored (US-39)."""
    return KeyOut.of(await container.account.save_api_key(user.id, body.provider, body.key))


@router.delete("/me/api-key", status_code=status.HTTP_204_NO_CONTENT)
async def delete_api_key(user: CurrentUser, container: Container) -> None:
    await container.account.delete_api_key(user.id)


@router.get("/me/settings")
async def get_settings(user: CurrentUser, container: Container) -> SettingsOut:
    return SettingsOut.of(await container.account.get_settings(user.id))


@router.patch("/me/settings")
async def update_settings(body: SettingsIn, user: CurrentUser, container: Container) -> SettingsOut:
    view = await container.account.update_settings(
        user.id, body.small_tasks_model, body.checking_model
    )
    return SettingsOut.of(view)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    body: DeleteAccountIn, user: CurrentUser, response: Response, container: Container
) -> None:
    await container.account.delete_account(user.id, body.password)
    clear_session_cookie(response, container)


@router.get("/models")
async def models(user: CurrentUser, container: Container) -> ModelsOut:
    return ModelsOut.of(await container.models.available_models(user.id))


@router.get("/llm/status")
async def llm_status(user: CurrentUser, container: Container) -> LLMStatusOut:
    return LLMStatusOut(status=await container.account.llm_status(user.id))


@router.post("/llm/status/check")
async def check_llm_status(user: CurrentUser, container: Container) -> LLMStatusOut:
    """*Check again* (architecture.md §5)."""
    return LLMStatusOut(status=await container.account.check_llm_status(user.id))
