import json
import random
import time
from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from apps.viewers.models import Viewer
from .models import GameSession, GameAttempt, GameContent, GameLevel, GameConfig
from apps.raffle.models import RaffleEntry


# ==========================================
# WORD SHUFFLE UTILITIES
# ==========================================

def shuffle_word(word):
    """Shuffle a word's letters and return the shuffled version."""
    letters = list(word.upper())
    random.shuffle(letters)
    return ''.join(letters)


def calculate_score(is_correct, time_spent, time_limit):
    """
    Calculate score based on correctness and speed.
    
    Scoring:
    - Correct answer: +10 points
    - Wrong answer: 0 points
    - Fast bonus: +2 points (if answered in <= 50% of time limit)
    """
    if not is_correct:
        return 0
    
    base_score = 10
    fast_bonus = 0
    
    # Fast bonus if answered in 50% or less of available time
    if time_spent <= (time_limit * 0.5):
        fast_bonus = 2
    
    return base_score + fast_bonus


# ==========================================
# WORD SHUFFLE VIEWS
# ==========================================

@api_view(['GET'])
def word_shuffle_game_page(request):
    """Render the Word Shuffle game page."""
    return render(request, 'games/word_shuffle.html')


@api_view(['GET'])
def start_word_shuffle_session(request):
    """
    Start a Word Shuffle game session.
    Returns all words for the level that the viewer needs to unscramble.
    
    Query params:
    - game_config_id: ID of the game configuration
    - level_id: ID of the game level
    - viewer_id: ID of the viewer playing
    """
    try:
        game_config_id = request.query_params.get('game_config_id')
        level_id = request.query_params.get('level_id')
        viewer_id = request.query_params.get('viewer_id')
        
        if not all([game_config_id, level_id, viewer_id]):
            return Response(
                {'error': 'Missing required parameters: game_config_id, level_id, viewer_id'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        game_config = get_object_or_404(GameConfig, id=game_config_id)
        level = get_object_or_404(GameLevel, id=level_id, game_config=game_config)
        viewer = get_object_or_404(Viewer, id=viewer_id)
        
        # Prepare level info for display (even if error)
        level_info = {
            'level_name': level.name,
            'time_limit_per_word': level.time_limit_seconds,
        }
        
        # Check if viewer has already completed this level (one attempt per difficulty)
        event = game_config.event
        existing_attempt = GameAttempt.objects.filter(
            viewer=viewer,
            session__game_config=game_config,
            session__level=level,
        ).exists()
        
        if existing_attempt:
            return Response(
                {
                    'error': 'You have already completed this difficulty level. Each player can only attempt each difficulty once.',
                    'game_session': level_info
                },
                status=status.HTTP_403_FORBIDDEN
            )
        
        # Get all active word content for this level
        word_contents = GameContent.objects.filter(
            game_config=game_config,
            level=level,
            content_type='word',
            is_active=True
        ).order_by('?')  # Random order
        
        if not word_contents.exists():
            return Response(
                {
                    'error': 'No words available for this level',
                    'game_session': level_info
                },
                status=status.HTTP_404_NOT_FOUND
            )
        
        # Prepare all words for the game
        words_data = []
        for content in word_contents:
            word = content.data.get('word', '').upper()
            shuffled = shuffle_word(word)
            words_data.append({
                'id': content.id,
                'word': word,
                'shuffled': shuffled,
                'points': content.points,
            })
        
        return Response({
            'success': True,
            'game_session': {
                'words': words_data,
                'total_words': len(words_data),
                'time_limit_per_word': level.time_limit_seconds,
                'level_name': level.name,
                'game_title': game_config.title,
            },
            'session_data': {
                'game_config_id': game_config_id,
                'level_id': level_id,
                'viewer_id': viewer_id,
            },
        }, status=status.HTTP_200_OK)
    
    except Exception as e:
        return Response(
            {'error': str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['POST'])
def submit_word_shuffle_answer(request):
    """
    Submit answers for Word Shuffle game (multiple words in one session).
    
    Expected POST data:
    {
        "answers": [
            {
                "word_content_id": 1,
                "user_answer": "INNOVATION",
                "correct_word": "INNOVATION",
                "time_spent": 35,
                "points": 10,
            },
            ...
        ],
        "total_time_spent": 150,
        "time_limit": 60,
        "game_config_id": 1,
        "level_id": 1,
        "viewer_id": 1
    }
    """
    try:
        answers = request.data.get('answers', [])
        total_time_spent = int(request.data.get('total_time_spent', 0))
        time_limit = int(request.data.get('time_limit', 60))
        game_config_id = request.data.get('game_config_id')
        level_id = request.data.get('level_id')
        viewer_id = request.data.get('viewer_id')
        
        if not all([answers, game_config_id, level_id, viewer_id]):
            return Response(
                {'error': 'Missing required fields'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Get game data
        game_config = get_object_or_404(GameConfig, id=game_config_id)
        level = get_object_or_404(GameLevel, id=level_id)
        viewer = get_object_or_404(Viewer, id=viewer_id)
        event = game_config.event
        
        # Calculate results
        total_score = 0
        correct_count = 0
        game_results = []
        total_bonus = 0
        
        for answer in answers:
            user_answer = answer.get('user_answer', '').strip().upper()
            correct_word = answer.get('correct_word', '').strip().upper()
            time_spent = int(answer.get('time_spent', 0))
            points = int(answer.get('points', 10))
            
            is_correct = user_answer == correct_word
            if is_correct:
                correct_count += 1
            
            # Calculate score for this word (only if correct)
            score = points if is_correct else 0
            
            # Calculate fast bonus (only if correct and answered in <= 50% of time limit)
            fast_bonus = 0
            if is_correct and time_spent <= (time_limit * 0.5):
                fast_bonus = 2
                total_bonus += fast_bonus
            
            total_score += score + fast_bonus
            
            game_results.append({
                'word_content_id': answer.get('word_content_id'),
                'word': correct_word,
                'user_answer': user_answer,
                'correct': is_correct,
                'time_spent': time_spent,
                'points': points,
                'score': score,
                'fast_bonus': fast_bonus,
            })
        
        # Get or create active game session
        session, created = GameSession.objects.get_or_create(
            event=event,
            game_config=game_config,
            level=level,
            is_active=True,
            defaults={'started_by': None}
        )
        
        # Update or create game attempt (handles if viewer already has an attempt in this session)
        attempt, created = GameAttempt.objects.update_or_create(
            session=session,
            viewer=viewer,
            defaults={
                'score': total_score,
                'time_spent_seconds': total_time_spent,
                'raw_answers': game_results,
                'fastest_correct_time': min([r['time_spent'] for r in game_results if r['correct']], default=None),
            }
        )
        
        # Update RaffleEntry with game_score for game-based raffle
        raffle_entry, entry_created = RaffleEntry.objects.get_or_create(
            event=event,
            viewer=viewer,
            defaults={'game_score': total_score}
        )
        if not entry_created:
            raffle_entry.game_score = total_score
            raffle_entry.save()
        
        return Response({
            'success': True,
            'result': {
                'total_score': total_score,
                'correct_count': correct_count,
                'total_words': len(answers),
                'total_time_spent': total_time_spent,
                'total_bonus': total_bonus,
                'answers': game_results,
            }
        }, status=status.HTTP_200_OK)
    
    except Exception as e:
        return Response(
            {'error': str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
def get_word_shuffle_leaderboard(request):
    """
    Get leaderboard for a Word Shuffle game session.
    
    Query params:
    - game_config_id: ID of the game configuration
    - level_id: ID of the game level
    """
    try:
        game_config_id = request.query_params.get('game_config_id')
        level_id = request.query_params.get('level_id')
        
        if not all([game_config_id, level_id]):
            return Response(
                {'error': 'Missing required parameters'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        game_config = get_object_or_404(GameConfig, id=game_config_id)
        level = get_object_or_404(GameLevel, id=level_id)
        event = game_config.event
        
        # Get active session
        session = GameSession.objects.filter(
            event=event,
            game_config=game_config,
            level=level,
            is_active=True
        ).first()
        
        if not session:
            return Response(
                {'error': 'No active game session'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        # Get all attempts sorted by score
        attempts = GameAttempt.objects.filter(session=session).order_by('-score')
        
        leaderboard = []
        for attempt in attempts:
            leaderboard.append({
                'rank': len(leaderboard) + 1,
                'viewer_name': attempt.viewer.name,
                'score': attempt.score,
                'time_spent': attempt.time_spent_seconds,
                'attempts_count': len(attempt.raw_answers) if attempt.raw_answers else 0,
            })
        
        return Response({
            'success': True,
            'game_title': game_config.title,
            'level_name': level.name,
            'leaderboard': leaderboard,
        }, status=status.HTTP_200_OK)
    
    except Exception as e:
        return Response(
            {'error': str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

