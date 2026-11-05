"""Curated Edge neural voice catalog for the studio."""
from __future__ import annotations

from typing import Dict, List

# id, display name, locale, language, gender, style
VOICE_CATALOG: List[Dict[str, str]] = [
    {"id": "en-US-AndrewNeural", "name": "Andrew", "locale": "en-US", "language": "English (US)", "gender": "Male", "style": "Conversational", "provider": "Edge"},
    {"id": "en-US-AvaNeural", "name": "Ava", "locale": "en-US", "language": "English (US)", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "en-US-EmmaNeural", "name": "Emma", "locale": "en-US", "language": "English (US)", "gender": "Female", "style": "Warm", "provider": "Edge"},
    {"id": "en-US-BrianNeural", "name": "Brian", "locale": "en-US", "language": "English (US)", "gender": "Male", "style": "Conversational", "provider": "Edge"},
    {"id": "en-US-JennyNeural", "name": "Jenny", "locale": "en-US", "language": "English (US)", "gender": "Female", "style": "Friendly", "provider": "Edge"},
    {"id": "en-US-AriaNeural", "name": "Aria", "locale": "en-US", "language": "English (US)", "gender": "Female", "style": "Expressive", "provider": "Edge"},
    {"id": "en-US-GuyNeural", "name": "Guy", "locale": "en-US", "language": "English (US)", "gender": "Male", "style": "Energetic", "provider": "Edge"},
    {"id": "en-US-ChristopherNeural", "name": "Christopher", "locale": "en-US", "language": "English (US)", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "en-GB-SoniaNeural", "name": "Sonia", "locale": "en-GB", "language": "English (UK)", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "en-GB-RyanNeural", "name": "Ryan", "locale": "en-GB", "language": "English (UK)", "gender": "Male", "style": "Conversational", "provider": "Edge"},
    {"id": "en-AU-NatashaNeural", "name": "Natasha", "locale": "en-AU", "language": "English (AU)", "gender": "Female", "style": "Friendly", "provider": "Edge"},
    {"id": "en-AU-WilliamMultilingualNeural", "name": "William", "locale": "en-AU", "language": "English (AU)", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "en-IN-NeerjaNeural", "name": "Neerja", "locale": "en-IN", "language": "English (India)", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "en-IN-PrabhatNeural", "name": "Prabhat", "locale": "en-IN", "language": "English (India)", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "hi-IN-SwaraNeural", "name": "Swara", "locale": "hi-IN", "language": "Hindi", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "hi-IN-MadhurNeural", "name": "Madhur", "locale": "hi-IN", "language": "Hindi", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "es-ES-ElviraNeural", "name": "Elvira", "locale": "es-ES", "language": "Spanish (Spain)", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "es-ES-AlvaroNeural", "name": "Álvaro", "locale": "es-ES", "language": "Spanish (Spain)", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "es-MX-DaliaNeural", "name": "Dalia", "locale": "es-MX", "language": "Spanish (Mexico)", "gender": "Female", "style": "Friendly", "provider": "Edge"},
    {"id": "fr-FR-DeniseNeural", "name": "Denise", "locale": "fr-FR", "language": "French", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "fr-FR-HenriNeural", "name": "Henri", "locale": "fr-FR", "language": "French", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "de-DE-KatjaNeural", "name": "Katja", "locale": "de-DE", "language": "German", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "de-DE-ConradNeural", "name": "Conrad", "locale": "de-DE", "language": "German", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "it-IT-ElsaNeural", "name": "Elsa", "locale": "it-IT", "language": "Italian", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "it-IT-DiegoNeural", "name": "Diego", "locale": "it-IT", "language": "Italian", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "pt-BR-FranciscaNeural", "name": "Francisca", "locale": "pt-BR", "language": "Portuguese (Brazil)", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "pt-BR-AntonioNeural", "name": "Antônio", "locale": "pt-BR", "language": "Portuguese (Brazil)", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "ja-JP-NanamiNeural", "name": "Nanami", "locale": "ja-JP", "language": "Japanese", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "ja-JP-KeitaNeural", "name": "Keita", "locale": "ja-JP", "language": "Japanese", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "ko-KR-SunHiNeural", "name": "Sun-Hi", "locale": "ko-KR", "language": "Korean", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "ko-KR-InJoonNeural", "name": "In-Joon", "locale": "ko-KR", "language": "Korean", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "zh-CN-XiaoxiaoNeural", "name": "Xiaoxiao", "locale": "zh-CN", "language": "Chinese (Mandarin)", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "zh-CN-YunxiNeural", "name": "Yunxi", "locale": "zh-CN", "language": "Chinese (Mandarin)", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "ru-RU-SvetlanaNeural", "name": "Svetlana", "locale": "ru-RU", "language": "Russian", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "ru-RU-DmitryNeural", "name": "Dmitry", "locale": "ru-RU", "language": "Russian", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "ar-SA-ZariyahNeural", "name": "Zariyah", "locale": "ar-SA", "language": "Arabic", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "ar-SA-HamedNeural", "name": "Hamed", "locale": "ar-SA", "language": "Arabic", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "tr-TR-EmelNeural", "name": "Emel", "locale": "tr-TR", "language": "Turkish", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "tr-TR-AhmetNeural", "name": "Ahmet", "locale": "tr-TR", "language": "Turkish", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "id-ID-GadisNeural", "name": "Gadis", "locale": "id-ID", "language": "Indonesian", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "id-ID-ArdiNeural", "name": "Ardi", "locale": "id-ID", "language": "Indonesian", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "vi-VN-HoaiMyNeural", "name": "Hoai My", "locale": "vi-VN", "language": "Vietnamese", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "vi-VN-NamMinhNeural", "name": "Nam Minh", "locale": "vi-VN", "language": "Vietnamese", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "th-TH-PremwadeeNeural", "name": "Premwadee", "locale": "th-TH", "language": "Thai", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "th-TH-NiwatNeural", "name": "Niwat", "locale": "th-TH", "language": "Thai", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "en-US-AndrewMultilingualNeural", "name": "Andrew Multilingual", "locale": "en-US", "language": "English (US)", "gender": "Male", "style": "Documentary", "provider": "Azure"},
    {"id": "en-US-AvaMultilingualNeural", "name": "Ava Multilingual", "locale": "en-US", "language": "English (US)", "gender": "Female", "style": "Natural", "provider": "Azure"},
    {"id": "en-US-EmmaMultilingualNeural", "name": "Emma Multilingual", "locale": "en-US", "language": "English (US)", "gender": "Female", "style": "Warm", "provider": "Azure"},
    {"id": "en-US-BrianMultilingualNeural", "name": "Brian Multilingual", "locale": "en-US", "language": "English (US)", "gender": "Male", "style": "Conversational", "provider": "Azure"},
    {"id": "21m00Tcm4TlvDq8ikWAM", "name": "Rachel (ElevenLabs)", "locale": "en-US", "language": "English (US)", "gender": "Female", "style": "Narrative", "provider": "ElevenLabs"},
    {"id": "pNInz6obpgDQGcFmaJgB", "name": "Adam (ElevenLabs)", "locale": "en-US", "language": "English (US)", "gender": "Male", "style": "Deep narration", "provider": "ElevenLabs"},
    {"id": "EXAVITQu4vr4xnSDxMaL", "name": "Bella (ElevenLabs)", "locale": "en-US", "language": "English (US)", "gender": "Female", "style": "Expressive", "provider": "ElevenLabs"},
    {"id": "TxGEqnHWrfWFTfGW9XjX", "name": "Josh (ElevenLabs)", "locale": "en-US", "language": "English (US)", "gender": "Male", "style": "Conversational", "provider": "ElevenLabs"},
]

LANGUAGE_CHOICES = ["All languages"] + sorted(
    {item["language"] for item in VOICE_CATALOG},
    key=lambda value: value.lower(),
)

_SAMPLES = {
    "English (US)": "Hello. This is a short natural voice test for the recap.",
    "English (UK)": "Hello. This is a short natural voice test for the recap.",
    "English (AU)": "Hello. This is a short natural voice test for the recap.",
    "English (India)": "Hello. This is a short natural voice test for the recap.",
    "Hindi": "नमस्ते। यह एक छोटा आवाज़ परीक्षण है।",
    "Spanish (Spain)": "Hola. Esta es una breve prueba de voz.",
    "Spanish (Mexico)": "Hola. Esta es una breve prueba de voz.",
    "French": "Bonjour. Ceci est un court test de voix.",
    "German": "Hallo. Dies ist ein kurzer Stimmentest.",
    "Italian": "Ciao. Questo è un breve test vocale.",
    "Portuguese (Brazil)": "Olá. Este é um breve teste de voz.",
    "Japanese": "こんにちは。これは短い音声テストです。",
    "Korean": "안녕하세요. 짧은 음성 테스트입니다.",
    "Chinese (Mandarin)": "你好。这是一段简短的语音测试。",
    "Russian": "Привет. Это короткая проверка голоса.",
    "Arabic": "مرحباً. هذا اختبار صوتي قصير.",
    "Turkish": "Merhaba. Bu kısa bir ses testidir.",
    "Indonesian": "Halo. Ini adalah tes suara singkat.",
    "Vietnamese": "Xin chào. Đây là một bài kiểm tra giọng nói ngắn.",
    "Thai": "สวัสดี นี่คือการทดสอบเสียงสั้น ๆ",
}


def sample_text(voice: Dict[str, str]) -> str:
    return _SAMPLES.get(voice.get("language", ""),
                       "Hello. This is a short voice test.")


def voices_for(language: str = "All languages", gender: str = "All genders",
               query: str = "", provider: str = "All providers") -> List[Dict[str, str]]:
    query = (query or "").strip().lower()
    result = []
    for voice in VOICE_CATALOG:
        if language != "All languages" and voice["language"] != language:
            continue
        if gender != "All genders" and voice["gender"] != gender:
            continue
        if provider != "All providers" and voice["provider"] != provider:
            continue
        if query and query not in " ".join(voice.values()).lower():
            continue
        result.append(voice)
    return result
