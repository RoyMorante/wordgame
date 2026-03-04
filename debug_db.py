import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from games.models import GameAttempt, GameSession, GameLevel
from apps.viewers.models import Viewer

# Check what's in the DB
print("=" * 60)
print("GAME SESSIONS:")
print("=" * 60)
sessions = GameSession.objects.all()
for session in sessions:
    print(f"ID: {session.id} | GameConfig: {session.game_config_id} | Level: {session.level.name} (ID: {session.level_id}) | Event: {session.event_id}")

print("\n" + "=" * 60)
print("GAME ATTEMPTS:")
print("=" * 60)
attempts = GameAttempt.objects.all()
for attempt in attempts:
    print(f"ID: {attempt.id} | Viewer ID: {attempt.viewer_id} | Session: {attempt.session_id} | Score: {attempt.score}")

print("\n" + "=" * 60)
print("GAME LEVELS:")
print("=" * 60)
levels = GameLevel.objects.all()
for level in levels:
    print(f"ID: {level.id} | GameConfig: {level.game_config_id} | Name: {level.name} | Time: {level.time_limit_seconds}s")

print("\n" + "=" * 60)
print(f"Total GameSessions: {len(sessions)}")
print(f"Total GameAttempts: {len(attempts)}")
print(f"Total GameLevels: {len(levels)}")
