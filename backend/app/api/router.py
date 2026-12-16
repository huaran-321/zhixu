from fastapi import APIRouter

from app.api.routes import auth, chat, conversations, knowledge, quiz, study

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(conversations.router)
api_router.include_router(chat.router)
api_router.include_router(knowledge.router)
api_router.include_router(quiz.router)
api_router.include_router(study.router)
