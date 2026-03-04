#!/usr/bin/env python
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from games.models import GameAttempt

# Delete all game attempts
count = GameAttempt.objects.count()
GameAttempt.objects.all().delete()
print(f"Cleared {count} game attempts from database")
