"""Azure AI Speech commercial TTS adapter."""
from __future__ import annotations

import os
from xml.sax.saxutils import escape

import requests

from core.audio.tts_base import TTSEngine
from core.ffmpeg_utils import probe


class AzureTTSEngine(TTSEngine):
    def __init__(self, subscription_key: str, region: str):
        if not subscription_key or not region:
            raise ValueError("Azure TTS requires subscription key and region")
        self.subscription_key = subscription_key
        self.region = region

    def build_ssml(self, text: str, voice: str, rate: str, pitch: str,
                   style: str = "documentary") -> str:
        style_xml = ""
        if style:
            style_xml = (
                f'<mstts:express-as style="{escape(style)}" styledegree="1.1">'
                f"{escape(text)}</mstts:express-as>")
        body = style_xml or escape(text)
        return (
            '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
            'xmlns:mstts="https://www.w3.org/2001/mstts" xml:lang="en-US">'
            f'<voice name="{escape(voice)}">'
            f'<prosody rate="{escape(rate)}" pitch="{escape(pitch)}">{body}</prosody>'
            "</voice></speak>")

    async def synthesize(self, text: str, output_path: str,
                         voice: str = "en-US-AndrewMultilingualNeural",
                         rate: str = "-4%", pitch: str = "+0Hz",
                         style: str = "documentary") -> float:
        ssml = self.build_ssml(text, voice, rate, pitch, style)
        url = f"https://{self.region}.tts.speech.microsoft.com/cognitiveservices/v1"
        headers = {
            "Ocp-Apim-Subscription-Key": self.subscription_key,
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3",
            "User-Agent": "AnimeAIStudio",
        }
        response = requests.post(url, headers=headers, data=ssml.encode("utf-8"), timeout=120)
        if response.status_code >= 400:
            raise RuntimeError(f"Azure TTS failed ({response.status_code}): {response.text[:300]}")
        with open(output_path, "wb") as handle:
            handle.write(response.content)
        info = probe(output_path)
        return float(info.get("duration", 0.0))
