#!/usr/bin/env python3
"""
ReviewX AI — 3-Minute HD MP4 Pitch Video Generator
Built for JustBuildLah with Gemini 4 for Everyone!

Reads `docs/demo/scenes.json` and produces `docs/demo/reviewx-pitch-3min.mp4`:
  - 1280x720 HD, 15fps, H.264 (yuv420p, faststart) + AAC Stereo 44.1kHz 128kbps
  - Multi-voice narration via macOS `say` (Samantha, Daniel, Rishi, Karen, Moira, Tessa)
    tuned to ~175-185s (~3:00 min) with RMS loudness normalization + ambient keynote bed
  - Deadlock-free video-only AVAssetWriter + AVMutableComposition passthrough mux
  - 6 custom animated dark-obsidian (#070B14) motion-graphics scenes with expressive
    SVG-rendered agent personas, synchronized subtitles, and live timeline bar

Usage:
  python3 docs/demo/build_pitch_video.py                   # Render full 3-min MP4
  python3 docs/demo/build_pitch_video.py --preview-frames /tmp/pitch_keyframes
  python3 docs/demo/build_pitch_video.py --benchmark 30    # Benchmark 30 frames
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import tempfile
import textwrap
import time
import wave
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_DIR = REPO_ROOT / "docs" / "demo"
ASSETS_DIR = REPO_ROOT / "docs" / "assets"
SCENES_JSON = DEMO_DIR / "scenes.json"
DEFAULT_OUTPUT = DEMO_DIR / "reviewx-pitch-3min.mp4"
HERO_PNG = ASSETS_DIR / "reviewx-hero.png"

WIDTH = 1280
HEIGHT = 720
FPS = 15
SAMPLE_RATE = 44100

# Voice casting tuned so 459 words + natural pauses land cleanly at ~180-188s (~3:00 min)
VOICE_MAP: dict[str, tuple[str, int]] = {
    "narrator": ("Samantha", 206),
    "agent_sci": ("Daniel", 210),
    "agent_risk": ("Rishi", 208),
    "agent_inn": ("Karen", 210),
    "agent_evi": ("Moira", 208),
    "agent_chair": ("Tessa", 202),
}

SPEAKER_META: dict[str, tuple[str, tuple[int, int, int]]] = {
    "narrator": ("NARRATOR", (56, 189, 248)),
    "orchestrator": ("ORBI · ORCHESTRATOR", (129, 140, 248)),
    "agent_sci": ("DR. SCI · RIGOR", (34, 211, 238)),
    "agent_evi": ("SCOUT EVI · GROUNDED", (52, 211, 153)),
    "agent_risk": ("RED RISK · CHALLENGE", (251, 113, 133)),
    "agent_inn": ("SPARK INN · COUNTER", (251, 191, 36)),
    "agent_chair": ("CHAIR AURA · VERDICT", (167, 139, 250)),
}

# Colors
BG_DARK = (7, 11, 20)
CARD_BG = (14, 22, 41)
CARD_BG_2 = (19, 30, 56)
BORDER_DIM = (30, 46, 82)
TEXT_WHITE = (248, 250, 252)
TEXT_DIM = (148, 163, 184)
TEXT_MUTED = (100, 116, 139)
CYAN = (34, 211, 238)
EMERALD = (52, 211, 153)
ROSE = (251, 113, 133)
AMBER = (251, 191, 36)
VIOLET = (167, 139, 250)
INDIGO = (129, 140, 248)
SKY = (56, 189, 248)

# Deadlock-free 2-stage native macOS encoder:
#   Stage 1: Single-input video-only AVAssetWriter (H.264 High Profile) -> temp video .mp4
#   Stage 2: AVMutableComposition + AVAssetExportSession (Passthrough, faststart) muxing video + AAC .m4a
OBJC_ENCODER_SRC = r"""
#import <Foundation/Foundation.h>
#import <AVFoundation/AVFoundation.h>
#import <CoreMedia/CoreMedia.h>
#import <CoreVideo/CoreVideo.h>
#include <stdio.h>
#include <stdlib.h>

static int read_exact(FILE *fp, uint8_t *buf, size_t n) {
    size_t got = 0;
    while (got < n) {
        size_t r = fread(buf + got, 1, n - got, fp);
        if (r == 0) return 0;
        got += r;
    }
    return 1;
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc < 6) {
            fprintf(stderr, "Usage: %s <out.mp4> <audio.m4a> <width> <height> <fps>\n", argv[0]);
            return 1;
        }
        NSString *outPath = [NSString stringWithUTF8String:argv[1]];
        NSString *audioPath = [NSString stringWithUTF8String:argv[2]];
        int width = atoi(argv[3]);
        int height = atoi(argv[4]);
        int fps = atoi(argv[5]);

        NSString *videoOnlyPath = [outPath stringByAppendingString:@".video_only.mp4"];
        NSFileManager *fm = [NSFileManager defaultManager];
        [fm removeItemAtPath:outPath error:nil];
        [fm removeItemAtPath:videoOnlyPath error:nil];

        NSError *err = nil;
        AVAssetWriter *writer = [[AVAssetWriter alloc] initWithURL:[NSURL fileURLWithPath:videoOnlyPath]
                                                          fileType:AVFileTypeMPEG4
                                                             error:&err];
        if (!writer || err) {
            fprintf(stderr, "AVAssetWriter init error: %s\n", [[err description] UTF8String]);
            return 2;
        }

        NSDictionary *videoSettings = @{
            AVVideoCodecKey: AVVideoCodecTypeH264,
            AVVideoWidthKey: @(width),
            AVVideoHeightKey: @(height),
            AVVideoCompressionPropertiesKey: @{
                AVVideoAverageBitRateKey: @3200000,
                AVVideoMaxKeyFrameIntervalKey: @(fps * 2),
                AVVideoProfileLevelKey: AVVideoProfileLevelH264HighAutoLevel,
            }
        };
        AVAssetWriterInput *vInput = [AVAssetWriterInput assetWriterInputWithMediaType:AVMediaTypeVideo
                                                                        outputSettings:videoSettings];
        vInput.expectsMediaDataInRealTime = NO;

        NSDictionary *pbAttrs = @{
            (NSString *)kCVPixelBufferPixelFormatTypeKey: @(kCVPixelFormatType_32BGRA),
            (NSString *)kCVPixelBufferWidthKey: @(width),
            (NSString *)kCVPixelBufferHeightKey: @(height),
        };
        AVAssetWriterInputPixelBufferAdaptor *adaptor =
            [AVAssetWriterInputPixelBufferAdaptor assetWriterInputPixelBufferAdaptorWithAssetWriterInput:vInput
                                                                             sourcePixelBufferAttributes:pbAttrs];
        [writer addInput:vInput];

        if (![writer startWriting]) {
            fprintf(stderr, "AVAssetWriter startWriting error: %s\n", [[writer.error description] UTF8String]);
            return 3;
        }
        [writer startSessionAtSourceTime:kCMTimeZero];

        size_t frameBytes = (size_t)width * (size_t)height * 4;
        uint8_t *rawBuf = (uint8_t *)malloc(frameBytes);
        if (!rawBuf) return 4;

        int64_t frameIdx = 0;
        while (read_exact(stdin, rawBuf, frameBytes)) {
            @autoreleasepool {
                while (!vInput.readyForMoreMediaData) {
                    [NSThread sleepForTimeInterval:0.001];
                }
                CVPixelBufferRef pb = NULL;
                CVReturn cvr = CVPixelBufferPoolCreatePixelBuffer(NULL, adaptor.pixelBufferPool, &pb);
                if (cvr != kCVReturnSuccess || !pb) {
                    fprintf(stderr, "PixelBuffer alloc failed: %d\n", cvr);
                    free(rawBuf);
                    return 5;
                }
                CVPixelBufferLockBaseAddress(pb, 0);
                uint8_t *dst = (uint8_t *)CVPixelBufferGetBaseAddress(pb);
                size_t bpr = CVPixelBufferGetBytesPerRow(pb);
                size_t rowBytes = (size_t)width * 4;
                if (bpr == rowBytes) {
                    memcpy(dst, rawBuf, frameBytes);
                } else {
                    for (int y = 0; y < height; y++) {
                        memcpy(dst + y * bpr, rawBuf + y * rowBytes, rowBytes);
                    }
                }
                CVPixelBufferUnlockBaseAddress(pb, 0);

                CMTime pts = CMTimeMake(frameIdx, fps);
                if (![adaptor appendPixelBuffer:pb withPresentationTime:pts]) {
                    fprintf(stderr, "appendPixelBuffer failed at frame %lld: %s\n",
                            frameIdx, [[writer.error description] UTF8String]);
                    CVPixelBufferRelease(pb);
                    free(rawBuf);
                    return 6;
                }
                CVPixelBufferRelease(pb);
                frameIdx++;
            }
        }
        free(rawBuf);
        [vInput markAsFinished];

        dispatch_semaphore_t wSem = dispatch_semaphore_create(0);
        [writer finishWritingWithCompletionHandler:^{
            dispatch_semaphore_signal(wSem);
        }];
        dispatch_semaphore_wait(wSem, DISPATCH_TIME_FOREVER);

        if (writer.status != AVAssetWriterStatusCompleted) {
            fprintf(stderr, "finishWriting failed: status=%ld err=%s\n",
                    (long)writer.status, [[writer.error description] UTF8String]);
            return 7;
        }
        fprintf(stderr, "Stage 1 complete: encoded %lld video frames (%dx%d @ %dfps)\n",
                frameIdx, width, height, fps);

        // Stage 2: Instant deadlock-free passthrough mux of video + AAC audio with faststart
        AVMutableComposition *comp = [AVMutableComposition composition];
        AVURLAsset *vAsset = [AVURLAsset URLAssetWithURL:[NSURL fileURLWithPath:videoOnlyPath] options:nil];
        AVURLAsset *aAsset = [AVURLAsset URLAssetWithURL:[NSURL fileURLWithPath:audioPath] options:nil];

#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
        NSArray<AVAssetTrack *> *vTracks = [vAsset tracksWithMediaType:AVMediaTypeVideo];
        NSArray<AVAssetTrack *> *aTracks = [aAsset tracksWithMediaType:AVMediaTypeAudio];
#pragma clang diagnostic pop

        if (vTracks.count == 0) {
            fprintf(stderr, "No video track in temp file\n");
            return 8;
        }
        CMTime vDur = vAsset.duration;
        AVMutableCompositionTrack *compV = [comp addMutableTrackWithMediaType:AVMediaTypeVideo
                                                             preferredTrackID:kCMPersistentTrackID_Invalid];
        if (![compV insertTimeRange:CMTimeRangeMake(kCMTimeZero, vDur) ofTrack:vTracks[0] atTime:kCMTimeZero error:&err]) {
            fprintf(stderr, "Insert video error: %s\n", [[err description] UTF8String]);
            return 9;
        }

        if (aTracks.count > 0) {
            CMTime aDur = CMTimeMinimum(vDur, aAsset.duration);
            AVMutableCompositionTrack *compA = [comp addMutableTrackWithMediaType:AVMediaTypeAudio
                                                                 preferredTrackID:kCMPersistentTrackID_Invalid];
            if (![compA insertTimeRange:CMTimeRangeMake(kCMTimeZero, aDur) ofTrack:aTracks[0] atTime:kCMTimeZero error:&err]) {
                fprintf(stderr, "Insert audio error: %s\n", [[err description] UTF8String]);
                return 10;
            }
        }

        AVAssetExportSession *exporter = [[AVAssetExportSession alloc] initWithAsset:comp
                                                                          presetName:AVAssetExportPresetPassthrough];
        exporter.outputURL = [NSURL fileURLWithPath:outPath];
        exporter.outputFileType = AVFileTypeMPEG4;
        exporter.shouldOptimizeForNetworkUse = YES;

        dispatch_semaphore_t eSem = dispatch_semaphore_create(0);
        [exporter exportAsynchronouslyWithCompletionHandler:^{
            dispatch_semaphore_signal(eSem);
        }];
        dispatch_semaphore_wait(eSem, DISPATCH_TIME_FOREVER);

        [fm removeItemAtPath:videoOnlyPath error:nil];

        if (exporter.status != AVAssetExportSessionStatusCompleted) {
            fprintf(stderr, "Export mux failed: status=%ld err=%s\n",
                    (long)exporter.status, [[exporter.error description] UTF8String]);
            return 11;
        }
        fprintf(stderr, "Stage 2 complete: faststart MP4 muxed -> %s (%.2fs)\n",
                [outPath UTF8String], CMTimeGetSeconds(vDur));
    }
    return 0;
}
"""


def load_font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    candidates = (
        [
            ("/System/Library/Fonts/Menlo.ttc", 1 if bold else 0),
            ("/System/Library/Fonts/Courier.ttc", 1 if bold else 0),
        ]
        if mono
        else [
            ("/System/Library/Fonts/Avenir Next.ttc", 0 if bold else 5),
            ("/System/Library/Fonts/HelveticaNeue.ttc", 1 if bold else 0),
            ("/System/Library/Fonts/Helvetica.ttc", 1 if bold else 0),
        ]
    )
    for path, idx in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size, index=idx)
            except Exception:
                try:
                    return ImageFont.truetype(path, size=size)
                except Exception:
                    pass
    return ImageFont.load_default()


def clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def ease_out(t: float) -> float:
    t = clamp01(t)
    return 1.0 - (1.0 - t) ** 3


def mascot_svg_markup(agent_id: str, accent: str, mood: str = "idle") -> str:
    """Self-contained 100x100 SVG markup for each of the 6 expressive ReviewX AI personas."""
    acc = ""
    if agent_id == "orchestrator":
        acc = '''
          <rect x="7" y="34" width="14" height="18" rx="3" fill="#1E1B4B" stroke="#818CF8" stroke-width="1.8"/>
          <line x1="10" y1="39" x2="18" y2="39" stroke="#C7D2FE" stroke-width="1.5" stroke-linecap="round"/>
          <line x1="10" y1="43" x2="16" y2="43" stroke="#818CF8" stroke-width="1.4" stroke-linecap="round"/>
          <rect x="79" y="32" width="14" height="18" rx="3" fill="#1E1B4B" stroke="#818CF8" stroke-width="1.8"/>
          <line x1="82" y1="37" x2="90" y2="37" stroke="#C7D2FE" stroke-width="1.5" stroke-linecap="round"/>
          <line x1="82" y1="41" x2="88" y2="41" stroke="#818CF8" stroke-width="1.4" stroke-linecap="round"/>
          <line x1="50" y1="26" x2="50" y2="17" stroke="#818CF8" stroke-width="2.5" stroke-linecap="round"/>
          <circle cx="50" cy="14" r="4.2" fill="#818CF8"/>'''
    elif agent_id == "agent_sci":
        acc = '''
          <path d="M40 27 Q50 18 60 27" fill="none" stroke="#22D3EE" stroke-width="2.4" stroke-linecap="round"/>
          <circle cx="50" cy="18" r="3" fill="#22D3EE"/>
          <path d="M82 55 L88 55 L88 61 L94 72 Q95 75 92 75 L78 75 Q75 75 76 72 L82 61 Z" fill="#083344" stroke="#22D3EE" stroke-width="1.8"/>
          <path d="M78 72 L92 72 L90 68 L80 68 Z" fill="#06B6D4" opacity="0.88"/>
          <circle cx="85" cy="61" r="1.8" fill="#67E8F9"/>'''
    elif agent_id == "agent_evi":
        acc = '''
          <line x1="50" y1="27" x2="50" y2="16" stroke="#34D399" stroke-width="2.5" stroke-linecap="round"/>
          <path d="M41 15 Q50 9 59 15" fill="none" stroke="#34D399" stroke-width="2.4" stroke-linecap="round"/>
          <circle cx="50" cy="14" r="2.8" fill="#6EE7B7"/>
          <circle cx="85" cy="59" r="7" fill="#064E3B" stroke="#34D399" stroke-width="2.2"/>
          <circle cx="83" cy="57" r="2" fill="#A7F3D0" opacity="0.7"/>
          <line x1="90" y1="64" x2="95" y2="70" stroke="#34D399" stroke-width="2.8" stroke-linecap="round"/>'''
    elif agent_id == "agent_risk":
        acc = '''
          <path d="M31 32 L25 18 L39 26 Z" fill="#881337" stroke="#FB7185" stroke-width="1.8" stroke-linejoin="round"/>
          <path d="M69 32 L75 18 L61 26 Z" fill="#881337" stroke="#FB7185" stroke-width="1.8" stroke-linejoin="round"/>
          <circle cx="50" cy="19" r="4.8" fill="#F43F5E"/>
          <path d="M84 53 L92 56 L92 63 Q92 69 84 73 Q76 69 76 63 L76 56 Z" fill="#4C0519" stroke="#FB7185" stroke-width="1.9"/>'''
    elif agent_id == "agent_inn":
        acc = '''
          <line x1="50" y1="27" x2="50" y2="20" stroke="#FBBF24" stroke-width="2.5"/>
          <circle cx="50" cy="14" r="6.2" fill="#F59E0B" stroke="#FEF08A" stroke-width="1.6"/>
          <line x1="50" y1="3" x2="50" y2="5.5" stroke="#FDE68A" stroke-width="1.8" stroke-linecap="round"/>
          <line x1="39" y1="7" x2="41.5" y2="9" stroke="#FDE68A" stroke-width="1.8" stroke-linecap="round"/>
          <line x1="61" y1="7" x2="58.5" y2="9" stroke="#FDE68A" stroke-width="1.8" stroke-linecap="round"/>
          <path d="M86 52 L88 57 L93 59 L88 61 L86 66 L84 61 L79 59 L84 57 Z" fill="#FBBF24"/>'''
    elif agent_id == "agent_chair":
        spark = (
            '<path d="M18 19 L20 24 L25 26 L20 28 L18 33 L16 28 L11 26 L16 24 Z" fill="#34D399"/>'
            if mood == "complete"
            else ""
        )
        acc = f'''
          <path d="M36 22 L40 12 L46 18 L50 10 L54 18 L60 12 L64 22 Z" fill="#5B21B6" stroke="#C4B5FD" stroke-width="1.8" stroke-linejoin="round"/>
          <line x1="78" y1="74" x2="88" y2="59" stroke="#C4B5FD" stroke-width="3" stroke-linecap="round"/>
          <rect x="82" y="50" width="13" height="7.5" rx="2.5" transform="rotate(33 88.5 53.75)" fill="#8B5CF6" stroke="#DDD6FE" stroke-width="1.5"/>
          {spark}'''

    if mood == "complete":
        eyes = f'<g stroke="{accent}" stroke-width="2.8" stroke-linecap="round" fill="none"><path d="M36.5 50 Q41 44.5 45.5 50"/><path d="M54.5 50 Q59 44.5 63.5 50"/></g>'
        mouth = f'<path d="M43 57 Q50 64 57 57" stroke="{accent}" stroke-width="2.4" stroke-linecap="round" fill="none"/>'
    else:
        eyes = f'<circle cx="41" cy="49" r="4.2" fill="{accent}"/><circle cx="59" cy="49" r="4.2" fill="{accent}"/><circle cx="42.4" cy="47.4" r="1.4" fill="#FFFFFF"/><circle cx="60.4" cy="47.4" r="1.4" fill="#FFFFFF"/>'
        if mood == "debating":
            eyes += '<line x1="36" y1="42" x2="45" y2="45" stroke="#FDA4AF" stroke-width="2.2" stroke-linecap="round"/><line x1="64" y1="42" x2="55" y2="45" stroke="#FDA4AF" stroke-width="2.2" stroke-linecap="round"/>'
            mouth = '<ellipse cx="50" cy="59.5" rx="4.2" ry="3.1" fill="#FB7185"/>'
        elif mood == "speaking":
            mouth = f'<ellipse cx="50" cy="59.2" rx="4.4" ry="3.1" fill="{accent}"/>'
        else:
            mouth = f'<path d="M45 58 Q50 62 55 58" stroke="{accent}" stroke-width="2.1" stroke-linecap="round" fill="none"/>'

    glasses = (
        '<g stroke="#67E8F9" stroke-width="1.8" fill="#06B6D4" fill-opacity="0.10">'
        '<circle cx="41" cy="49" r="6.8"/><circle cx="59" cy="49" r="6.8"/><line x1="47.8" y1="49" x2="52.2" y2="49"/>'
        '</g>'
        if agent_id == "agent_sci"
        else ""
    )
    ring_col = "#FB7185" if mood == "debating" else ("#34D399" if mood == "complete" else accent)

    return f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="120" height="120" viewBox="0 0 100 100">
  <defs>
    <linearGradient id="shell" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#1E293B"/>
      <stop offset="100%" stop-color="#0F172A"/>
    </linearGradient>
    <radialGradient id="aura" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{ring_col}" stop-opacity="0.32"/>
      <stop offset="100%" stop-color="{ring_col}" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <circle cx="50" cy="52" r="46" fill="url(#aura)"/>
  {acc}
  <rect x="19" y="47" width="6" height="16" rx="3" fill="{accent}" opacity="0.9"/>
  <rect x="75" y="47" width="6" height="16" rx="3" fill="{accent}" opacity="0.9"/>
  <rect x="23" y="26" width="54" height="50" rx="22" fill="url(#shell)" stroke="{ring_col}" stroke-width="2.8"/>
  <rect x="30" y="36" width="40" height="30" rx="13" fill="#060A15" stroke="#1E293B" stroke-width="1.2"/>
  <path d="M36 40 Q42 38 48 39" stroke="#FFFFFF" stroke-opacity="0.18" stroke-width="2" stroke-linecap="round" fill="none"/>
  <ellipse cx="35.5" cy="56" rx="3.4" ry="2" fill="{accent}" opacity="0.36"/>
  <ellipse cx="64.5" cy="56" rx="3.4" ry="2" fill="{accent}" opacity="0.36"/>
  {eyes}
  {glasses}
  {mouth}
  <ellipse cx="50" cy="86" rx="16" ry="3.2" fill="{accent}" opacity="0.28"/>
</svg>'''


def render_svg_to_rgba(svg_str: str, w: int, h: int, tmp_dir: Path, name: str) -> Image.Image:
    svg_p = tmp_dir / f"{name}.svg"
    png_p = tmp_dir / f"{name}.png"
    svg_p.write_text(svg_str, encoding="utf-8")
    subprocess.run(["rsvg-convert", "-w", str(w), "-h", str(h), "-o", str(png_p), str(svg_p)], check=True)
    return Image.open(png_p).convert("RGBA")


def build_base_backdrop() -> Image.Image:
    """Pre-render rich dark-obsidian backdrop with subtle grid, nebulae, and static top header chrome."""
    yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH].astype(np.float32)
    r = np.full((HEIGHT, WIDTH), 7.0, dtype=np.float32)
    g = np.full((HEIGHT, WIDTH), 11.0, dtype=np.float32)
    b = np.full((HEIGHT, WIDTH), 20.0, dtype=np.float32)

    d1 = np.exp(-(((xx - WIDTH * 0.5) / 520.0) ** 2 + ((yy - HEIGHT * 0.14) / 260.0) ** 2))
    r += 34 * d1
    g += 32 * d1
    b += 84 * d1

    d2 = np.exp(-(((xx - WIDTH * 0.14) / 360.0) ** 2 + ((yy - HEIGHT * 0.52) / 280.0) ** 2))
    r += 4 * d2
    g += 34 * d2
    b += 52 * d2

    d3 = np.exp(-(((xx - WIDTH * 0.86) / 360.0) ** 2 + ((yy - HEIGHT * 0.54) / 280.0) ** 2))
    r += 42 * d3
    g += 20 * d3
    b += 56 * d3

    grid_mask = ((xx.astype(np.int32) % 32 == 0) | (yy.astype(np.int32) % 32 == 0)).astype(np.float32)
    r += 10 * grid_mask
    g += 15 * grid_mask
    b += 28 * grid_mask

    rgb = np.stack([np.clip(r, 0, 255), np.clip(g, 0, 255), np.clip(b, 0, 255)], axis=-1).astype(np.uint8)
    base = Image.fromarray(rgb).convert("RGBA")

    # Pre-draw static header bar & caption frame once onto base backdrop for speed
    draw = ImageDraw.Draw(base, "RGBA")
    draw.rectangle([0, 0, WIDTH, 54], fill=(10, 16, 32, 240))
    draw.line([0, 54, WIDTH, 54], fill=BORDER_DIM, width=1)
    draw.rounded_rectangle([24, 12, 54, 42], radius=8, fill=(99, 102, 241))
    draw.polygon([(39, 16), (42, 24), (50, 27), (42, 30), (39, 38), (36, 30), (28, 27), (36, 24)], fill=TEXT_WHITE)
    draw.text((66, 15), "ReviewX AI", font=load_font(19, bold=True), fill=TEXT_WHITE)
    draw.text((186, 19), "·  JustBuildLah with Gemini 4 for Everyone!  ·  Built with Gemini 4 Neon", font=load_font(13, bold=True), fill=(147, 197, 253))
    draw.rounded_rectangle([32, 608, WIDTH - 32, 686], radius=14, fill=(8, 13, 26, 232), outline=BORDER_DIM, width=1)
    draw.rectangle([32, 698, WIDTH - 140, 706], fill=(18, 28, 52))
    return base


def synthesize_audio_timeline(
    scenes: list[dict[str, Any]],
    tmp_dir: Path,
    prefer_say: bool = True,
) -> tuple[Path, list[dict[str, Any]], float, str]:
    """
    Synthesize synchronized multi-voice narration (via macOS `say` when available)
    mixed with a subtle obsidian keynote ambient bed, or a rich harmonic keynote
    soundtrack if `say` is unavailable in the current environment.
    """
    say_works = False
    if prefer_say and shutil.which("say"):
        probe_wav = tmp_dir / "probe_say.wav"
        try:
            subprocess.run(
                ["say", "-v", "Samantha", "-r", "196", "--data-format=LEI16@44100", "-o", str(probe_wav), "ReviewX"],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if probe_wav.exists():
                with wave.open(str(probe_wav), "rb") as w:
                    if w.getnframes() > 4000:
                        say_works = True
        except Exception:
            say_works = False

    audio_mode = "macOS multi-voice say TTS + ambient keynote bed" if say_works else "procedural stereo keynote soundtrack (say unavailable in sandbox)"

    cursor = 0.55
    events: list[dict[str, Any]] = []
    voice_clips: list[tuple[float, np.ndarray]] = []

    for s_idx, scene in enumerate(scenes):
        scene_start = cursor
        for seg_idx, seg in enumerate(scene["narration_segments"]):
            speaker = seg["speaker"]
            text = seg["text"]
            if say_works:
                voice, rate = VOICE_MAP.get(speaker, ("Samantha", 196))
                wav_p = tmp_dir / f"s{s_idx}_{seg_idx}_{speaker}.wav"
                subprocess.run(
                    ["say", "-v", voice, "-r", str(rate), "--data-format=LEI16@44100", "-o", str(wav_p), text],
                    check=True,
                )
                with wave.open(str(wav_p), "rb") as w:
                    pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
                nz = np.where(np.abs(pcm) > 0.008)[0]
                if len(nz) > 0:
                    lo = max(0, nz[0] - int(0.04 * SAMPLE_RATE))
                    hi = min(len(pcm), nz[-1] + int(0.06 * SAMPLE_RATE))
                    pcm = pcm[lo:hi]
                rms = float(np.sqrt(np.mean(pcm ** 2)) + 1e-6)
                pcm = np.clip(pcm * (0.18 / rms), -0.92, 0.92)
                dur = len(pcm) / float(SAMPLE_RATE)
                voice_clips.append((cursor, pcm))
            else:
                words = max(1, len(text.split()))
                dur = max(2.6, words / 2.56)

            events.append({
                "scene_index": s_idx,
                "scene_id": scene["id"],
                "visual_type": scene["visual_type"],
                "scene_title": scene["title"],
                "scene_badge": scene["badge"],
                "seg_index": seg_idx,
                "speaker": speaker,
                "text": text,
                "wrapped": textwrap.wrap(text, width=86),
                "start": cursor,
                "end": cursor + dur,
                "scene_start": scene_start,
            })
            cursor += dur + (0.26 if seg_idx < len(scene["narration_segments"]) - 1 else 0.0)

        scene_end = cursor + 0.50
        for ev in events:
            if ev["scene_index"] == s_idx:
                ev["scene_end"] = scene_end
        cursor = scene_end

    total_duration = cursor + 0.85
    n_samples = int(total_duration * SAMPLE_RATE)

    t = np.arange(n_samples, dtype=np.float32) / float(SAMPLE_RATE)
    chords = [
        [130.81, 155.56, 196.00, 293.66],
        [103.83, 155.56, 207.65, 246.94],
        [155.56, 196.00, 233.08, 293.66],
        [116.54, 174.61, 233.08, 261.63],
    ]
    bed_l = np.zeros(n_samples, dtype=np.float32)
    bed_r = np.zeros(n_samples, dtype=np.float32)
    chord_len = int(4.0 * SAMPLE_RATE)
    for ci, start_idx in enumerate(range(0, n_samples, chord_len)):
        end_idx = min(n_samples, start_idx + chord_len)
        seg_t = t[start_idx:end_idx] - t[start_idx]
        env = np.minimum(1.0, seg_t / 0.45) * np.minimum(1.0, (seg_t[-1] - seg_t + 0.01) / 0.45)
        freqs = chords[ci % len(chords)]
        sig_l = np.zeros_like(seg_t)
        sig_r = np.zeros_like(seg_t)
        for fi, f0 in enumerate(freqs):
            sig_l += 0.25 * np.sin(2 * np.pi * f0 * seg_t + fi * 0.4)
            sig_r += 0.25 * np.sin(2 * np.pi * (f0 * 1.003) * seg_t + fi * 0.7)
        bed_l[start_idx:end_idx] += sig_l * env
        bed_r[start_idx:end_idx] += sig_r * env

    bed_gain = 0.045 if say_works else 0.16
    mix_l = bed_l * bed_gain
    mix_r = bed_r * bed_gain

    agent_pitch = {
        "narrator": 523.25,
        "agent_sci": 587.33,
        "agent_risk": 440.00,
        "agent_inn": 659.25,
        "agent_evi": 698.46,
        "agent_chair": 783.99,
    }
    for ev in events:
        if ev["seg_index"] == 0 or ev["visual_type"] == "agent_studio_demo":
            s0 = int(ev["start"] * SAMPLE_RATE)
            clen = int(0.42 * SAMPLE_RATE)
            s1 = min(n_samples, s0 + clen)
            if s1 > s0:
                ct = np.arange(s1 - s0, dtype=np.float32) / float(SAMPLE_RATE)
                f_ch = agent_pitch.get(ev["speaker"], 523.25)
                chime = np.sin(2 * np.pi * f_ch * ct) * np.exp(-ct * 9.0) * (0.06 if say_works else 0.14)
                mix_l[s0:s1] += chime
                mix_r[s0:s1] += chime

    for start_sec, pcm in voice_clips:
        s0 = int(start_sec * SAMPLE_RATE)
        s1 = min(n_samples, s0 + len(pcm))
        if s1 > s0:
            mix_l[s0:s1] += pcm[: s1 - s0]
            mix_r[s0:s1] += pcm[: s1 - s0]

    fade_in = min(n_samples, int(0.35 * SAMPLE_RATE))
    fade_out = min(n_samples, int(0.8 * SAMPLE_RATE))
    mix_l[:fade_in] *= np.linspace(0, 1, fade_in, dtype=np.float32)
    mix_r[:fade_in] *= np.linspace(0, 1, fade_in, dtype=np.float32)
    mix_l[-fade_out:] *= np.linspace(1, 0, fade_out, dtype=np.float32)
    mix_r[-fade_out:] *= np.linspace(1, 0, fade_out, dtype=np.float32)

    peak = float(max(np.max(np.abs(mix_l)), np.max(np.abs(mix_r)), 1e-6))
    if peak > 0.92:
        mix_l *= 0.92 / peak
        mix_r *= 0.92 / peak

    stereo = np.column_stack([
        (mix_l * 32767.0).astype(np.int16),
        (mix_r * 32767.0).astype(np.int16),
    ]).ravel()

    wav_master = tmp_dir / "master_audio.wav"
    with wave.open(str(wav_master), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(stereo.tobytes())

    aac_path = tmp_dir / "master_audio.m4a"
    subprocess.run(
        ["afconvert", "-f", "m4af", "-d", "aac", "-b", "128000", str(wav_master), str(aac_path)],
        check=True,
    )
    return aac_path, events, total_duration, audio_mode


class PitchFrameRenderer:
    """Fast, cached broadcast-grade 1280x720 animated motion-graphics renderer for all 6 scenes."""

    def __init__(self, scenes: list[dict[str, Any]], events: list[dict[str, Any]], total_dur: float, tmp_dir: Path):
        self.scenes = scenes
        self.events = events
        self.total_dur = total_dur
        self.backdrop = build_base_backdrop()

        # Pre-compute scene boundaries & chapter tick x-positions once
        self.scene_bounds: list[tuple[float, float, list[dict[str, Any]]]] = []
        self.chapter_xs: list[int] = []
        for s_idx in range(len(scenes)):
            evs = [e for e in events if e["scene_index"] == s_idx]
            s0 = 0.0 if s_idx == 0 else evs[0]["scene_start"]
            s1 = total_dur if s_idx == len(scenes) - 1 else evs[-1]["scene_end"]
            self.scene_bounds.append((s0, s1, evs))
            if s_idx > 0:
                self.chapter_xs.append(32 + int((WIDTH - 172) * (evs[0]["scene_start"] / total_dur)))

        # Pre-scale hero PNG once to viewport master (~700x530) for ultra-fast Ken Burns crop
        self.hero_master = None
        if HERO_PNG.exists():
            self.hero_master = Image.open(HERO_PNG).convert("RGBA").resize((700, 520), Image.Resampling.LANCZOS)

        # Pre-render & pre-resize all 6 expressive agent avatars once (zero per-frame resize!)
        self.avatars_104: dict[tuple[str, str], Image.Image] = {}
        self.avatars_82: dict[tuple[str, str], Image.Image] = {}
        self.avatars_54: dict[tuple[str, str], Image.Image] = {}
        agent_colors = {
            "orchestrator": "#818CF8",
            "agent_sci": "#22D3EE",
            "agent_evi": "#34D399",
            "agent_risk": "#FB7185",
            "agent_inn": "#FBBF24",
            "agent_chair": "#A78BFA",
        }
        for aid, hex_col in agent_colors.items():
            for mood in ("idle", "speaking", "debating", "complete"):
                im104 = render_svg_to_rgba(mascot_svg_markup(aid, hex_col, mood), 104, 104, tmp_dir, f"av_{aid}_{mood}")
                self.avatars_104[(aid, mood)] = im104
                self.avatars_82[(aid, mood)] = im104.resize((82, 82), Image.Resampling.LANCZOS)
                self.avatars_54[(aid, mood)] = im104.resize((54, 54), Image.Resampling.LANCZOS)

        # Pre-load ALL fonts once (zero per-frame TTC file opens!)
        self.f_hero = load_font(54, bold=True)
        self.f_close = load_font(48, bold=True)
        self.f_tag = load_font(26, bold=True)
        self.f_h2 = load_font(26, bold=True)
        self.f_h3 = load_font(19, bold=True)
        self.f_body = load_font(16, bold=False)
        self.f_body_b = load_font(16, bold=True)
        self.f_small = load_font(13, bold=False)
        self.f_small_b = load_font(13, bold=True)
        self.f_mono = load_font(12, bold=True, mono=True)
        self.f_mono_xs = load_font(10, bold=True, mono=True)
        self.f_mono_lg = load_font(16, bold=True, mono=True)
        self.f_mono_url = load_font(22, bold=True, mono=True)
        self.f_caption = load_font(17, bold=True)
        m_tot, s_tot = divmod(int(round(self.total_dur)), 60)
        self.tot_clock = f"{m_tot:02d}:{s_tot:02d}"

    def _active_context(self, t: float) -> tuple[dict[str, Any], dict[str, Any] | None]:
        active_ev = None
        for ev in self.events:
            if ev["start"] <= t <= ev["end"]:
                active_ev = ev
                break
        for s_idx, (s0, s1, evs) in enumerate(self.scene_bounds):
            if s0 <= t <= s1:
                return ({"scene": self.scenes[s_idx], "s_idx": s_idx, "s0": s0, "s1": s1, "evs": evs}, active_ev)
        s0, s1, evs = self.scene_bounds[-1]
        return ({"scene": self.scenes[-1], "s_idx": len(self.scenes) - 1, "s0": s0, "s1": s1, "evs": evs}, active_ev)

    def _draw_pill(self, draw: ImageDraw.ImageDraw, x: int, y: int, text: str, fill, outline, text_col, font=None) -> int:
        font = font or self.f_mono
        bbox = draw.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        pw = tw + 22
        ph = th + 12
        draw.rounded_rectangle([x, y, x + pw, y + ph], radius=ph // 2, fill=fill, outline=outline, width=2)
        draw.text((x + 11, y + 5), text, font=font, fill=text_col)
        return pw

    def _draw_chrome(self, draw: ImageDraw.ImageDraw, ctx: dict[str, Any], ev: dict[str, Any] | None, t: float) -> None:
        scene = ctx["scene"]

        # Active Scene Badge (Top Right)
        badge_txt = scene["badge"]
        bb = draw.textbbox((0, 0), badge_txt, font=self.f_mono)
        bw = bb[2] - bb[0] + 34
        bx = WIDTH - bw - 24
        draw.rounded_rectangle([bx, 13, bx + bw, 41], radius=14, fill=(15, 29, 54), outline=SKY, width=1)
        pulse_r = 4 + 1.2 * math.sin(t * 5.0)
        draw.ellipse([bx + 10, 27 - pulse_r, bx + 10 + 2 * pulse_r, 27 + pulse_r], fill=EMERALD)
        draw.text((bx + 25, 19), badge_txt, font=self.f_mono, fill=(186, 230, 253))

        # Synchronized Subtitles inside pre-drawn bottom box
        cap_y0 = 608
        if ev is not None:
            sp_label, sp_col = SPEAKER_META.get(ev["speaker"], ("NARRATOR", SKY))
            pw = self._draw_pill(draw, 48, cap_y0 + 11, sp_label, (17, 26, 48), sp_col, sp_col, self.f_mono)
            seg_prog = clamp01((t - ev["start"]) / max(0.1, ev["end"] - ev["start"]))
            wrapped = ev["wrapped"]
            if len(wrapped) <= 2:
                lines = wrapped
            else:
                max_start = len(wrapped) - 2
                idx0 = min(max_start, int(seg_prog * (max_start + 1)))
                lines = wrapped[idx0 : idx0 + 2]
            for li, line in enumerate(lines):
                lx = 48 + pw + 16 if li == 0 else 48
                if li == 0 and len(line) > 68:
                    draw.text((48, cap_y0 + 38), lines[0], font=self.f_caption, fill=TEXT_WHITE)
                    if len(lines) > 1:
                        draw.text((48, cap_y0 + 58), lines[1], font=self.f_small, fill=TEXT_DIM)
                    break
                draw.text((lx, cap_y0 + 12 + li * 28), line, font=self.f_caption if li == 0 else self.f_body, fill=TEXT_WHITE if li == 0 else (203, 213, 225))
        else:
            draw.text((52, cap_y0 + 28), scene["title"], font=self.f_body_b, fill=TEXT_DIM)

        # Bottom Timeline Progress Bar
        bar_y = 698
        prog = clamp01(t / max(0.1, self.total_dur))
        fill_x = 32 + int((WIDTH - 172) * prog)
        draw.rectangle([32, bar_y, fill_x, bar_y + 8], fill=INDIGO)
        draw.ellipse([fill_x - 5, bar_y - 2, fill_x + 5, bar_y + 10], fill=CYAN)
        for cx in self.chapter_xs:
            draw.line([cx, bar_y - 2, cx, bar_y + 10], fill=(71, 85, 105), width=2)

        m_cur, s_cur = divmod(int(t), 60)
        draw.text((WIDTH - 126, bar_y - 5), f"{m_cur:02d}:{s_cur:02d} / {self.tot_clock}", font=self.f_mono, fill=TEXT_DIM)

    def _scene_hero(self, img: Image.Image, draw: ImageDraw.ImageDraw, ctx: dict[str, Any], local_t: float) -> None:
        a1 = ease_out(local_t / 0.8)
        y_off = int((1.0 - a1) * 18)
        self._draw_pill(draw, 44, 80 + y_off, "JUSTBUILDLAH WITH GEMINI 4 FOR EVERYONE!", (30, 27, 75), INDIGO, (224, 231, 255))

        draw.text((44, 120 + y_off), "ReviewX AI", font=self.f_hero, fill=TEXT_WHITE)
        draw.text((44, 186 + y_off), "Don't just generate ideas.", font=self.f_h2, fill=SKY)
        draw.text((44, 218 + y_off), "Challenge them.", font=self.f_h2, fill=EMERALD)

        # Elegant developer credit pill directly beneath main hero tagline
        dev_credit = ctx["scene"].get("developer_credit", "Developed by Phyo May Thet")
        bb_d = draw.textbbox((0, 0), dev_credit, font=self.f_body_b)
        dw = bb_d[2] - bb_d[0] + 44
        dy = 264 + y_off
        draw.rounded_rectangle([44, dy, 44 + dw, dy + 36], radius=18, fill=(24, 20, 56), outline=VIOLET, width=2)
        draw.ellipse([58, dy + 13, 68, dy + 23], fill=EMERALD)
        draw.text((76, dy + 7), dev_credit, font=self.f_body_b, fill=(237, 233, 254))

        hero_bullets = [
            "Adversarial Multi-Agent Research QA Platform",
            "6 Expressive AI Reviewers + 3-Round Debate Engine",
            "Quantitative Before & After Revision Rigor Deltas",
            "Built with Gemini 4 Neon for JustBuildLah",
        ]
        for i, pt in enumerate(hero_bullets):
            p_a = ease_out((local_t - 0.5 - i * 0.4) / 0.5)
            if p_a <= 0.02:
                continue
            py = 320 + i * 52 + int((1.0 - p_a) * 14)
            draw.rounded_rectangle([44, py, 548, py + 42], radius=10, fill=CARD_BG, outline=BORDER_DIM, width=1)
            dot_col = [CYAN, EMERALD, ROSE, VIOLET][i % 4]
            draw.ellipse([58, py + 15, 70, py + 27], fill=dot_col)
            draw.text((82, py + 12), pt, font=self.f_small_b, fill=TEXT_WHITE)

        vx0, vy0, vx1, vy1 = 582, 84, 1244, 578
        draw.rounded_rectangle([vx0 - 3, vy0 - 3, vx1 + 3, vy1 + 3], radius=20, fill=CARD_BG, outline=INDIGO, width=2)
        if self.hero_master is not None:
            vw, vh = vx1 - vx0 - 8, vy1 - vy0 - 8
            zoom = 1.0 + 0.05 * clamp01(local_t / 18.0)
            cw = int(self.hero_master.width / zoom)
            ch = int(self.hero_master.height / zoom)
            cx0 = (self.hero_master.width - cw) // 2
            cy0 = (self.hero_master.height - ch) // 2
            cropped = self.hero_master.crop((cx0, cy0, cx0 + cw, cy0 + ch)).resize((vw, vh), Image.Resampling.BILINEAR)
            img.paste(cropped, (vx0 + 4, vy0 + 4))

        hx = vx0 + 12
        for htxt in ["Built with Gemini 4 Neon", "6 Expressive Agents", "3-Round Debate"]:
            pw = self._draw_pill(draw, hx, 536, htxt, (11, 18, 36), CYAN, (186, 230, 253))
            hx += pw + 10

    def _scene_problem(self, img: Image.Image, draw: ImageDraw.ImageDraw, ctx: dict[str, Any], local_t: float) -> None:
        draw.text((44, 74), "The Problem: Writing Faster ≠ Thinking More Critically", font=self.f_h2, fill=TEXT_WHITE)
        draw.text((44, 108), "Conventional AI polishes prose while masking fatal experimental & safety flaws.", font=self.f_body, fill=TEXT_DIM)

        lx0, ly0, lx1, ly1 = 44, 152, 622, 582
        draw.rounded_rectangle([lx0, ly0, lx1, ly1], radius=18, fill=(22, 12, 24), outline=ROSE, width=2)
        draw.text((lx0 + 24, ly0 + 20), "CONVENTIONAL GENERATIVE AI", font=self.f_mono, fill=ROSE)
        draw.text((lx0 + 24, ly0 + 42), "Writes Faster — Hides Fatal Flaws", font=self.f_h3, fill=TEXT_WHITE)

        flaws = [
            ("SMALL N=38 COHORT", "Underpowered single-lab evaluation masks variance"),
            ("ERA5 t+6h LEAKAGE", "Future atmospheric reanalysis leaks target signal"),
            ("MISSING SOTA BASELINES", "Omits CoCiP, OpenVLA, Octo & modern benchmarks"),
            ("DEFERRED SAFETY", "DO-178C, EASA 2A & torque envelopes left unmodeled"),
        ]
        for i, (ftitle, fdesc) in enumerate(flaws):
            fa = ease_out((local_t - 0.6 - i * 1.2) / 0.55)
            if fa <= 0.02:
                continue
            fy = ly0 + 92 + i * 74 + int((1.0 - fa) * 14)
            draw.rounded_rectangle([lx0 + 22, fy, lx1 - 22, fy + 60], radius=12, fill=(44, 11, 26), outline=ROSE, width=1)
            draw.polygon([(lx0 + 42, fy + 13), (lx0 + 34, fy + 27), (lx0 + 50, fy + 27)], fill=ROSE)
            draw.text((lx0 + 58, fy + 11), ftitle, font=self.f_small_b, fill=(253, 164, 175))
            draw.text((lx0 + 38, fy + 34), fdesc, font=self.f_small, fill=(226, 232, 240))

        risk_pct = clamp01(0.25 + 0.68 * ease_out(local_t / 7.5))
        draw.text((lx0 + 24, ly1 - 44), f"PEER-REVIEW REJECTION RISK: {int(risk_pct*100)}%", font=self.f_mono, fill=ROSE)
        draw.rounded_rectangle([lx0 + 24, ly1 - 22, lx1 - 24, ly1 - 10], radius=6, fill=(45, 16, 30))
        draw.rounded_rectangle([lx0 + 24, ly1 - 22, lx0 + 24 + int((lx1 - lx0 - 48) * risk_pct), ly1 - 10], radius=6, fill=ROSE)

        rx0, ry0, rx1, ry1 = 656, 152, 1236, 582
        draw.rounded_rectangle([rx0, ry0, rx1, ry1], radius=18, fill=CARD_BG, outline=EMERALD, width=2)
        draw.text((rx0 + 24, ry0 + 20), "REVIEWX AI · BUILT WITH GEMINI 4 NEON", font=self.f_mono, fill=EMERALD)
        draw.text((rx0 + 24, ry0 + 42), "Adversarial Rigor Before Execution", font=self.f_h3, fill=TEXT_WHITE)

        fixes = [
            ("6 EXPRESSIVE AI REVIEWERS", "Parallel Scientific, Evidence, Risk & Innovation board"),
            ("GOOGLE SEARCH GROUNDING", "Live external citation & SOTA benchmark verification"),
            ("3-ROUND ADVERSARIAL DEBATE", "Automated CHALLENGE -> COUNTER -> VERIFY turns"),
            ("QUANTIFIED REVISION DELTA", "Verifies real before-and-after readiness score lift"),
        ]
        for i, (stitle, sdesc) in enumerate(fixes):
            sa = ease_out((local_t - 1.6 - i * 1.2) / 0.55)
            if sa <= 0.02:
                continue
            sy = ry0 + 92 + i * 74 + int((1.0 - sa) * 14)
            draw.rounded_rectangle([rx0 + 22, sy, rx1 - 22, sy + 60], radius=12, fill=(10, 34, 38), outline=EMERALD, width=1)
            draw.ellipse([rx0 + 34, sy + 12, rx0 + 48, sy + 26], fill=EMERALD)
            draw.line([(rx0 + 38, sy + 19), (rx0 + 40, sy + 22), (rx0 + 45, sy + 16)], fill=(7, 11, 20), width=2)
            draw.text((rx0 + 56, sy + 11), stitle, font=self.f_small_b, fill=(110, 231, 183))
            draw.text((rx0 + 38, sy + 34), sdesc, font=self.f_small, fill=(226, 232, 240))

        rigor_pct = clamp01(0.35 + 0.54 * ease_out((local_t - 2.0) / 7.5))
        draw.text((rx0 + 24, ry1 - 44), f"PRE-SUBMISSION READINESS LIFT: {int(rigor_pct*100)}/100", font=self.f_mono, fill=EMERALD)
        draw.rounded_rectangle([rx0 + 24, ry1 - 22, rx1 - 24, ry1 - 10], radius=6, fill=(15, 29, 52))
        draw.rounded_rectangle([rx0 + 24, ry1 - 22, rx0 + 24 + int((rx1 - rx0 - 48) * rigor_pct), ry1 - 10], radius=6, fill=EMERALD)

    def _scene_gemini4_arch(self, img: Image.Image, draw: ImageDraw.ImageDraw, ctx: dict[str, Any], ev: dict[str, Any] | None, local_t: float) -> None:
        draw.text((44, 72), "Which Parts Are Powered by Gemini 4 & 3.8?", font=self.f_h2, fill=TEXT_WHITE)
        draw.text((44, 106), "Every stage of the SSE multi-agent pipeline maps to a purpose-fit Gemini model.", font=self.f_body, fill=TEXT_DIM)

        seg_idx = ev["seg_index"] if ev else 2
        stages = [
            (
                "01 · INGESTION & EXTRACTION",
                "gemini-3.8-flash · gemini-4-neon",
                CYAN,
                ["Parses .PDF / .DOCX / .MD", "Extracts claims[], methods{}", "Detects unstated assumptions", "Zero-latency SSE dispatch"],
                seg_idx >= 0,
                seg_idx == 0,
            ),
            (
                "02 · 4x PARALLEL REVIEWERS",
                "gemini-4-neon · Search Grounding",
                EMERALD,
                ["Dr. Sci: Rigor & leakage", "Scout Evi: Search Grounding", "Red Risk: Safety & DO-178C", "Spark Inn: Frontier novelty"],
                seg_idx >= 1,
                seg_idx == 1,
            ),
            (
                "03 · DEBATE & CHAIR AURA",
                "gemini-4-neon · gemini-4-carbon",
                VIOLET,
                ["3-Round Adversarial Debate", "CHALLENGE -> COUNTER -> VERIFY", "0-100 Readiness + Delta Engine", "Prioritized P0/P1/P2 edits"],
                seg_idx >= 2,
                seg_idx == 2,
            ),
            (
                "04 · LIVE AUDIO & VOICE",
                "gemini-4-live · 3.8-flash-tts",
                SKY,
                ["Chair Executive Briefing WAV", "Multi-Speaker Debate Replay", "Voice Dictation (/transcribe)", "Synced live graph captions"],
                seg_idx >= 2,
                seg_idx == 2,
            ),
        ]

        card_w = 282
        gap = 20
        x0 = 44
        for i, (stitle, model_tag, col, bullets, lit, current) in enumerate(stages):
            cx = x0 + i * (card_w + gap)
            cy0, cy1 = 152, 560
            border_w = 3 if current else (2 if lit else 1)
            bg = CARD_BG_2 if current else CARD_BG
            outline = col if lit else BORDER_DIM
            draw.rounded_rectangle([cx, cy0, cx + card_w, cy1], radius=16, fill=bg, outline=outline, width=border_w)
            draw.rounded_rectangle([cx + 18, cy0, cx + card_w - 18, cy0 + 5], radius=2, fill=outline)

            draw.text((cx + 16, cy0 + 20), stitle, font=self.f_small_b, fill=col if lit else TEXT_MUTED)
            self._draw_pill(draw, cx + 14, cy0 + 48, model_tag, (9, 15, 30), outline, col if lit else TEXT_DIM, self.f_mono)

            for bi, btxt in enumerate(bullets):
                by = cy0 + 98 + bi * 46
                draw.rounded_rectangle([cx + 14, by, cx + card_w - 14, by + 36], radius=8, fill=(10, 17, 34), outline=BORDER_DIM, width=1)
                draw.ellipse([cx + 24, by + 13, cx + 32, by + 21], fill=col if lit else TEXT_MUTED)
                draw.text((cx + 42, by + 10), btxt, font=self.f_small, fill=TEXT_WHITE if lit else TEXT_DIM)

            if i == 1:
                for ai, aid in enumerate(["agent_sci", "agent_evi", "agent_risk", "agent_inn"]):
                    av = self.avatars_54[(aid, "speaking" if current else "idle")]
                    img.paste(av, (cx + 18 + ai * 62, cy1 - 74), av)
            elif i == 2:
                for ri, (rl, rc) in enumerate([("R1", ROSE), ("R2", CYAN), ("R3", EMERALD)]):
                    rx = cx + 22 + ri * 82
                    draw.rounded_rectangle([rx, cy1 - 62, rx + 72, cy1 - 30], radius=15, fill=(11, 20, 40), outline=rc, width=2)
                    draw.text((rx + 25, cy1 - 53), rl, font=self.f_mono, fill=rc)
            elif i == 3:
                for b in range(14):
                    amp = 1.0 if current else 0.3
                    bh = int(8 + 34 * amp * (0.5 + 0.5 * math.sin(local_t * 6.5 + b * 0.7)))
                    bx = cx + 22 + b * 17
                    by = cy1 - 44 - bh // 2
                    draw.rounded_rectangle([bx, by, bx + 10, by + bh], radius=4, fill=SKY if b % 2 == 0 else VIOLET)
            else:
                p = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(local_t * 2.5))
                draw.text((cx + 16, cy1 - 64), "SSE STREAMING EXTRACTION", font=self.f_mono, fill=CYAN)
                draw.rounded_rectangle([cx + 16, cy1 - 42, cx + card_w - 16, cy1 - 30], radius=6, fill=(10, 17, 34))
                draw.rounded_rectangle([cx + 16, cy1 - 42, cx + 16 + int((card_w - 32) * p), cy1 - 30], radius=6, fill=CYAN)

            if i < 3:
                ax0 = cx + card_w + 2
                ax1 = cx + card_w + gap - 2
                ay = (cy0 + cy1) // 2
                draw.line([ax0, ay, ax1, ay], fill=col if lit else BORDER_DIM, width=3)
                px = ax0 + int((ax1 - ax0) * ((local_t * 1.4 + i * 0.3) % 1.0))
                draw.ellipse([px - 4, ay - 4, px + 4, ay + 4], fill=TEXT_WHITE)

    def _scene_agent_studio(self, img: Image.Image, draw: ImageDraw.ImageDraw, ctx: dict[str, Any], ev: dict[str, Any] | None, local_t: float) -> None:
        active_speaker = ev["speaker"] if ev else "agent_chair"
        seg_idx = ev["seg_index"] if ev else 5
        live_url = ctx["scene"].get("live_demo_url", "https://reviewx-ai-bkjcv5lbfa-uc.a.run.app/")

        # Sleek browser/live-deployment bar at top-left (cleanly clear of Orbi & Dr. Sci)
        bar_txt = f"LIVE ON CLOUD RUN  ·  {live_url}"
        bb_u = draw.textbbox((0, 0), bar_txt, font=self.f_mono)
        u_w = bb_u[2] - bb_u[0] + 38
        draw.rounded_rectangle([38, 66, 38 + u_w, 96], radius=15, fill=(9, 26, 34), outline=EMERALD, width=2)
        pr = 4 + 1.1 * math.sin(local_t * 5.0)
        draw.ellipse([50, 81 - pr, 50 + 2 * pr, 81 + pr], fill=EMERALD)
        draw.text((66, 73), bar_txt, font=self.f_mono, fill=(167, 243, 208))

        draw.ellipse([155, 118, 1125, 566], outline=(30, 46, 82), width=2)
        draw.ellipse([285, 174, 995, 514], outline=(36, 56, 102), width=1)

        # Curved debate arc behind central desk
        packet_map = {
            "agent_risk": ((1040, 224), (240, 224), -72, "CHALLENGE!", ROSE),
            "agent_inn": ((1040, 434), (240, 232), -64, "COUNTER!", AMBER),
            "agent_evi": ((240, 434), (580, 518), 38, "VERIFY!", EMERALD),
        }
        if active_speaker in packet_map:
            p0, p1, arch, _plbl, pcol = packet_map[active_speaker]
            pts = [
                (
                    int(p0[0] + (p1[0] - p0[0]) * (k / 20.0)),
                    int(p0[1] + (p1[1] - p0[1]) * (k / 20.0) + arch * math.sin(math.pi * (k / 20.0))),
                )
                for k in range(21)
            ]
            draw.line(pts, fill=pcol, width=2)

        # Central Holographic Research Desk
        dx0, dy0, dx1, dy1 = 385, 198, 895, 444
        desk_col = EMERALD if active_speaker == "agent_chair" else (ROSE if active_speaker == "agent_risk" else INDIGO)
        draw.rounded_rectangle([dx0, dy0, dx1, dy1], radius=24, fill=(14, 24, 48), outline=desk_col, width=3)
        self._draw_pill(draw, 540, dy0 + 14, "AVIATION & AEROSPACE AI", (23, 37, 84), SKY, (125, 211, 252))
        draw.text((442, dy0 + 48), "Zero-Contrail 4D Trajectory AI", font=self.f_h2, fill=TEXT_WHITE)

        chips = [("41.2% contrail cut", CYAN), ("N=38 summer only", ROSE), ("ERA5 t+6h leakage", INDIGO)]
        cx_c = dx0 + 24
        for ctxt, ccol in chips:
            pw = self._draw_pill(draw, cx_c, dy0 + 86, ctxt, (11, 20, 40), ccol, ccol, self.f_mono)
            cx_c += pw + 10

        r1_lit = active_speaker in ("agent_sci", "agent_risk")
        r2_lit = active_speaker == "agent_inn"
        r3_lit = active_speaker in ("agent_evi", "agent_chair")
        rounds = [("R1 CHALLENGE", ROSE, r1_lit), ("R2 COUNTER", CYAN, r2_lit), ("R3 VERIFY", EMERALD, r3_lit)]
        rx_c = dx0 + 36
        for rlbl, rcol, lit in rounds:
            pw = self._draw_pill(draw, rx_c, dy0 + 128, rlbl, (35, 14, 34) if lit else (10, 16, 32), rcol if lit else BORDER_DIM, rcol if lit else TEXT_MUTED, self.f_mono)
            rx_c += pw + 18

        if active_speaker == "agent_chair" and ev is not None:
            p_chair = ease_out((local_t - (ev["start"] - ctx["s0"])) / 2.2)
            score = int(round(53 + 36 * p_chair))
        elif seg_idx >= 5:
            score = 89
        else:
            score = 53
        delta = score - 53
        sc_col = EMERALD if score >= 82 else (VIOLET if score > 53 else TEXT_DIM)

        draw.text((dx0 + 26, dy0 + 174), "READINESS SCORE DELTA", font=self.f_mono, fill=TEXT_DIM)
        draw.text((dx0 + 258, dy0 + 170), f"53/100 → {score}/100 (+{delta})", font=self.f_mono_lg, fill=sc_col)
        bar_x0, bar_x1, bar_y = dx0 + 26, dx1 - 26, dy0 + 198
        draw.rounded_rectangle([bar_x0, bar_y, bar_x1, bar_y + 12], radius=6, fill=(10, 18, 36))
        draw.rounded_rectangle([bar_x0, bar_y, bar_x0 + int((bar_x1 - bar_x0) * (score / 100.0)), bar_y + 12], radius=6, fill=sc_col)

        if score >= 80:
            ex = dx0 + 98
            for fmt, fcol in [("EXPORT .DOCX", SKY), ("EXPORT .PDF", ROSE), ("EXPORT .MD", EMERALD)]:
                pw = self._draw_pill(draw, ex, dy0 + 216, fmt, (11, 22, 42), fcol, fcol, self.f_mono)
                ex += pw + 12

        if active_speaker in packet_map:
            p0, p1, arch, plbl, pcol = packet_map[active_speaker]
            u = (local_t * 0.75) % 1.0
            px = int(p0[0] + (p1[0] - p0[0]) * u)
            py = int(p0[1] + (p1[1] - p0[1]) * u + arch * math.sin(math.pi * u))
            self._draw_pill(draw, px - 46, py - 14, plbl, (32, 12, 28), pcol, pcol, self.f_mono)

        positions = [
            ("orchestrator", "Orbi", "Orchestrator", 640, 118, INDIGO),
            ("agent_sci", "Dr. Sci", "agent_sci", 172, 232, CYAN),
            ("agent_risk", "Red Risk", "agent_risk", 1108, 232, ROSE),
            ("agent_evi", "Scout Evi", "agent_evi", 172, 434, EMERALD),
            ("agent_inn", "Spark Inn", "agent_inn", 1108, 434, AMBER),
            ("agent_chair", "Chair Aura", "agent_chair", 640, 524, VIOLET),
        ]
        bubbles = {
            "orchestrator": (716, 78, "Extracting 4D contrail claims..."),
            "agent_sci": (38, 126, "Only N=38 flights + ERA5 t+6h leakage!"),
            "agent_risk": (886, 126, "ICAO Doc 4444 & EASA 2A deferred!"),
            "agent_evi": (38, 330, "Search Grounding: Missing CoCiP!"),
            "agent_inn": (900, 330, "51-member ECMWF ENS fixes it!"),
            "agent_chair": (716, 492, "Consensus: 53 -> 89/100 (+36)!"),
        }

        for idx_a, (aid, name, role, cx, cy, col) in enumerate(positions):
            is_spk = (aid == active_speaker) or (active_speaker == "narrator" and aid == "orchestrator")
            mood = (
                "complete"
                if (aid == "agent_chair" and score >= 85)
                else ("debating" if (is_spk and aid in ("agent_sci", "agent_risk")) else ("speaking" if is_spk else "idle"))
            )
            bob = int(-5 * math.sin(local_t * 3.8 + idx_a))
            if is_spk:
                rr = 56 + int(6 * math.sin(local_t * 7.0))
                draw.ellipse([cx - rr, cy - rr + bob, cx + rr, cy + rr + bob], outline=col, width=3)
            av = self.avatars_104[(aid, mood)]
            img.paste(av, (cx - 52, cy - 52 + bob), av)

            draw.rounded_rectangle([cx - 56, cy + 40, cx + 56, cy + 72], radius=9, fill=(10, 17, 34), outline=col if is_spk else BORDER_DIM, width=2 if is_spk else 1)
            tb = draw.textbbox((0, 0), name, font=self.f_small_b)
            draw.text((cx - (tb[2] - tb[0]) // 2, cy + 43), name, font=self.f_small_b, fill=TEXT_WHITE)
            rb = draw.textbbox((0, 0), role, font=self.f_mono_xs)
            draw.text((cx - (rb[2] - rb[0]) // 2, cy + 57), role, font=self.f_mono_xs, fill=col)

            if is_spk and aid in bubbles:
                bx, by, btxt = bubbles[aid]
                self._draw_pill(draw, bx, by, btxt, (14, 24, 48), col, TEXT_WHITE, self.f_small_b)

    def _scene_use_cases(self, img: Image.Image, draw: ImageDraw.ImageDraw, ctx: dict[str, Any], local_t: float) -> None:
        draw.text((44, 74), "What Is ReviewX AI Useful For?", font=self.f_h2, fill=TEXT_WHITE)
        draw.text((44, 108), "Production-ready critical thinking across academia, frontier R&D, and funding boards.", font=self.f_body, fill=TEXT_DIM)

        cards = [
            ("01 · ACADEMIC & PHD LABS", "Pre-Submission Stress Testing", CYAN,
             ["Catch statistical & leakage flaws before peer review", "Verify literature coverage with Search Grounding", "Iterate drafts with quantified readiness score lift"]),
            ("02 · FRONTIER R&D TEAMS", "Safety & Certification Readiness", ROSE,
             ["Aviation AI: DO-178C, EASA AI Level 2A, ICAO 4444", "Embodied Robotics: ISO/TS 15066 & latency tails", "Materials & Energy: Reproducibility & baseline checks"]),
            ("03 · GRANT & R&D COMMITTEES", "Auditable Version Rigor Deltas", EMERALD,
             ["Compare v1 vs v2 revisions quantitatively (+36 pts)", "Inspect 3-round adversarial debate transcripts", "Export approved .DOCX / .PDF / .MD dossiers"]),
            ("04 · LIVE ON GOOGLE CLOUD RUN", "Live Deployed Demo & One-Command Local", VIOLET,
             ["LIVE: reviewx-ai-bkjcv5lbfa-uc.a.run.app", "Local full stack in 1 command: make start", "Zero-key Simulation or Live Gemini 4 Neon"]),
        ]

        cw, ch = 582, 202
        positions = [(44, 152), (654, 152), (44, 376), (654, 376)]
        for i, ((kicker, title, col, items), (cx, cy)) in enumerate(zip(cards, positions)):
            a = ease_out((local_t - i * 1.2) / 0.6)
            if a <= 0.02:
                continue
            oy = int((1.0 - a) * 16)
            draw.rounded_rectangle([cx, cy + oy, cx + cw, cy + ch + oy], radius=16, fill=CARD_BG, outline=col, width=2)
            draw.rounded_rectangle([cx + 22, cy + oy, cx + cw - 22, cy + 4 + oy], radius=2, fill=col)
            draw.text((cx + 24, cy + 18 + oy), kicker, font=self.f_mono, fill=col)
            draw.text((cx + 24, cy + 40 + oy), title, font=self.f_h3, fill=TEXT_WHITE)
            for bi, btxt in enumerate(items):
                by = cy + 82 + bi * 36 + oy
                if i == 3 and bi == 0:
                    # Highlight live Cloud Run URL pill on Card 4
                    draw.rounded_rectangle([cx + 22, by - 5, cx + cw - 24, by + 25], radius=9, fill=(9, 30, 38), outline=EMERALD, width=2)
                    draw.ellipse([cx + 34, by + 5, cx + 44, by + 15], fill=EMERALD)
                    draw.text((cx + 54, by + 2), "https://reviewx-ai-bkjcv5lbfa-uc.a.run.app/", font=self.f_mono, fill=(167, 243, 208))
                else:
                    draw.ellipse([cx + 26, by + 6, cx + 34, by + 14], fill=col)
                    draw.text((cx + 46, by), btxt, font=self.f_small_b, fill=(226, 232, 240))

    def _scene_closing(self, img: Image.Image, draw: ImageDraw.ImageDraw, ctx: dict[str, Any], local_t: float) -> None:
        a = ease_out(local_t / 0.9)
        y_off = int((1.0 - a) * 16)
        cx = WIDTH // 2
        live_url = ctx["scene"].get("live_demo_url", "https://reviewx-ai-bkjcv5lbfa-uc.a.run.app/")

        # Compact glowing emblem at top
        rr = 42 + int(3 * math.sin(local_t * 3.0))
        draw.ellipse([cx - rr, 102 - rr + y_off, cx + rr, 102 + rr + y_off], outline=VIOLET, width=2)
        draw.rounded_rectangle([cx - 30, 72 + y_off, cx + 30, 132 + y_off], radius=16, fill=(99, 102, 241), outline=SKY, width=2)
        draw.polygon([(cx, 82 + y_off), (cx + 6, 96 + y_off), (cx + 20, 102 + y_off), (cx + 6, 108 + y_off), (cx, 122 + y_off), (cx - 6, 108 + y_off), (cx - 20, 102 + y_off), (cx - 6, 96 + y_off)], fill=TEXT_WHITE)

        t1 = "ReviewX AI"
        b1 = draw.textbbox((0, 0), t1, font=self.f_close)
        draw.text((cx - (b1[2] - b1[0]) // 2, 146 + y_off), t1, font=self.f_close, fill=TEXT_WHITE)

        t2 = "Don't just generate ideas. Challenge them."
        b2 = draw.textbbox((0, 0), t2, font=self.f_tag)
        draw.text((cx - (b2[2] - b2[0]) // 2, 206 + y_off), t2, font=self.f_tag, fill=EMERALD)

        aids = ["orchestrator", "agent_sci", "agent_evi", "agent_risk", "agent_inn", "agent_chair"]
        start_x = cx - (len(aids) * 102) // 2 + 10
        for i, aid in enumerate(aids):
            av = self.avatars_82[(aid, "complete" if aid == "agent_chair" else "speaking")]
            bob = int(-4 * math.sin(local_t * 3.5 + i * 0.7))
            img.paste(av, (start_x + i * 102, 246 + bob + y_off), av)

        # Centerpiece Glowing Live Cloud Run Demo Card
        card_w = 820
        card_x0 = cx - card_w // 2
        card_y0 = 342 + y_off
        draw.rounded_rectangle([card_x0 - 3, card_y0 - 3, card_x0 + card_w + 3, card_y0 + 86], radius=20, fill=(9, 26, 36), outline=EMERALD, width=3)
        kicker = "TRY LIVE DEMO  ·  DEPLOYED ON GOOGLE CLOUD RUN"
        bk = draw.textbbox((0, 0), kicker, font=self.f_mono)
        kw = bk[2] - bk[0]
        pr = 4.5 + 1.2 * math.sin(local_t * 5.0)
        dot_x = cx - kw // 2 - 18
        draw.ellipse([dot_x - pr, card_y0 + 21 - pr, dot_x + pr, card_y0 + 21 + pr], fill=EMERALD)
        draw.text((cx - kw // 2, card_y0 + 13), kicker, font=self.f_mono, fill=(110, 231, 183))

        bu = draw.textbbox((0, 0), live_url, font=self.f_mono_url)
        draw.text((cx - (bu[2] - bu[0]) // 2, card_y0 + 42), live_url, font=self.f_mono_url, fill=TEXT_WHITE)

        # Secondary local CLI command pill
        cmd = "$ make start   ·   Zero-Key Simulation or Live Gemini 4 Neon"
        bc = draw.textbbox((0, 0), cmd, font=self.f_mono)
        cw = bc[2] - bc[0] + 36
        draw.rounded_rectangle([cx - cw // 2, 444 + y_off, cx + cw // 2, 478 + y_off], radius=12, fill=(10, 17, 34), outline=CYAN, width=1)
        draw.text((cx - (bc[2] - bc[0]) // 2, 453 + y_off), cmd, font=self.f_mono, fill=(186, 230, 253))

        # Prominent Hackathon Event Banner
        ev_txt = "Built with Gemini 4 Neon  ·  JustBuildLah with Gemini 4 for Everyone!"
        be = draw.textbbox((0, 0), ev_txt, font=self.f_h3)
        ew = be[2] - be[0] + 76
        draw.rounded_rectangle([cx - ew // 2, 498 + y_off, cx + ew // 2, 544 + y_off], radius=23, fill=(30, 27, 75), outline=INDIGO, width=2)
        for sx in (cx - ew // 2 + 22, cx + ew // 2 - 22):
            sy = 521 + y_off
            draw.polygon([(sx, sy - 8), (sx + 2.5, sy - 2.5), (sx + 8, sy), (sx + 2.5, sy + 2.5), (sx, sy + 8), (sx - 2.5, sy + 2.5), (sx - 8, sy), (sx - 2.5, sy - 2.5)], fill=SKY)
        draw.text((cx - (be[2] - be[0]) // 2, 510 + y_off), ev_txt, font=self.f_h3, fill=(224, 231, 255))

    def render_frame(self, t: float) -> Image.Image:
        img = self.backdrop.copy()
        draw = ImageDraw.Draw(img, "RGBA")
        ctx, ev = self._active_context(t)
        local_t = max(0.0, t - ctx["s0"])
        vtype = ctx["scene"]["visual_type"]

        if vtype == "hero":
            self._scene_hero(img, draw, ctx, local_t)
        elif vtype == "problem":
            self._scene_problem(img, draw, ctx, local_t)
        elif vtype == "gemini4_arch":
            self._scene_gemini4_arch(img, draw, ctx, ev, local_t)
        elif vtype == "agent_studio_demo":
            self._scene_agent_studio(img, draw, ctx, ev, local_t)
        elif vtype == "use_cases":
            self._scene_use_cases(img, draw, ctx, local_t)
        else:
            self._scene_closing(img, draw, ctx, local_t)

        self._draw_chrome(draw, ctx, ev, t)
        return img


def compile_objc_encoder(tmp_dir: Path) -> Path:
    enc_src = tmp_dir / "av_encoder.m"
    enc_bin = tmp_dir / "av_encoder"
    enc_src.write_text(OBJC_ENCODER_SRC, encoding="utf-8")
    subprocess.run(
        [
            "clang", "-O2", "-fobjc-arc",
            "-framework", "Foundation", "-framework", "AVFoundation",
            "-framework", "CoreMedia", "-framework", "CoreVideo",
            str(enc_src), "-o", str(enc_bin),
        ],
        check=True,
    )
    return enc_bin


def encode_mp4(renderer: PitchFrameRenderer, aac_path: Path, total_dur: float, out_mp4: Path, tmp_dir: Path) -> None:
    total_frames = int(round(total_dur * FPS))
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    t_start = time.perf_counter()

    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin:
        cmd = [
            ffmpeg_bin, "-y",
            "-f", "rawvideo", "-vcodec", "rawvideo",
            "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS),
            "-i", "pipe:0",
            "-i", str(aac_path),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "fast", "-crf", "20",
            "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
            "-movflags", "+faststart", "-shortest",
            str(out_mp4),
        ]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        assert proc.stdin is not None
        for f in range(total_frames):
            frame = renderer.render_frame(f / float(FPS)).convert("RGB")
            proc.stdin.write(frame.tobytes())
            if f % (FPS * 5) == 0 or f == total_frames - 1:
                print(f"  Rendered {f+1}/{total_frames} frames ({f / FPS:.1f}s / {total_dur:.1f}s) [{time.perf_counter()-t_start:.1f}s elapsed]", flush=True)
        proc.stdin.close()
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg exited with code {rc}")
        return

    enc_bin = compile_objc_encoder(tmp_dir)
    proc = subprocess.Popen(
        [str(enc_bin), str(out_mp4), str(aac_path), str(WIDTH), str(HEIGHT), str(FPS)],
        stdin=subprocess.PIPE,
    )
    assert proc.stdin is not None
    for f in range(total_frames):
        frame = renderer.render_frame(f / float(FPS))
        # Fast native C Pillow RGBA -> BGRA pack (zero numpy allocation)
        proc.stdin.write(frame.tobytes("raw", "BGRA"))
        if f % (FPS * 5) == 0 or f == total_frames - 1:
            print(f"  Rendered {f+1}/{total_frames} frames ({f / FPS:.1f}s / {total_dur:.1f}s) [{time.perf_counter()-t_start:.1f}s elapsed]", flush=True)
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"AVFoundation encoder exited with code {rc}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build ReviewX AI 3-minute HD pitch video.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Output MP4 path")
    parser.add_argument("--preview-frames", type=Path, default=None, help="Only render 1 keyframe PNG per scene into this directory")
    parser.add_argument("--benchmark", type=int, default=0, help="Benchmark rendering N frames across all scenes + BGRA pack + ObjC compile")
    parser.add_argument("--no-say", action="store_true", help="Skip macOS say TTS probe")
    args = parser.parse_args()

    scenes = json.loads(SCENES_JSON.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="reviewx_pitch_") as tmp:
        tmp_dir = Path(tmp)
        aac_path, events, total_dur, audio_mode = synthesize_audio_timeline(scenes, tmp_dir, prefer_say=not args.no_say)
        print(f"Audio ready ({audio_mode}): {aac_path} | total_duration={total_dur:.2f}s ({total_dur/60:.2f} min)", flush=True)
        renderer = PitchFrameRenderer(scenes, events, total_dur, tmp_dir)

        if args.benchmark > 0:
            compile_objc_encoder(tmp_dir)
            n = args.benchmark
            t0 = time.perf_counter()
            total_bytes = 0
            for i in range(n):
                ts = (i / float(n)) * total_dur
                raw = renderer.render_frame(ts).tobytes("raw", "BGRA")
                total_bytes += len(raw)
            dt = time.perf_counter() - t0
            ms_per_frame = (dt / n) * 1000.0
            total_frames = int(round(total_dur * FPS))
            est_sec = (ms_per_frame / 1000.0) * total_frames
            print(
                f"BENCHMARK: {n} frames in {dt:.3f}s ({ms_per_frame:.2f} ms/frame, {n/dt:.1f} fps) | "
                f"Estimated full render ({total_frames} frames @ {FPS}fps): {est_sec:.1f}s | ObjC encoder compiled cleanly!",
                flush=True,
            )
            return 0

        if args.preview_frames:
            args.preview_frames.mkdir(parents=True, exist_ok=True)
            for s_idx, scene in enumerate(scenes):
                evs = [e for e in events if e["scene_index"] == s_idx]
                sample_t = (evs[0]["start"] + evs[-1]["end"]) / 2.0
                if scene["visual_type"] == "agent_studio_demo" and len(evs) >= 3:
                    renderer.render_frame((evs[2]["start"] + evs[2]["end"]) / 2.0).convert("RGB").save(args.preview_frames / f"scene_{s_idx+1}_debate.png")
                    renderer.render_frame(evs[-1]["end"] - 0.5).convert("RGB").save(args.preview_frames / f"scene_{s_idx+1}_chair.png")
                else:
                    renderer.render_frame(sample_t).convert("RGB").save(args.preview_frames / f"scene_{s_idx+1}_{scene['visual_type']}.png")
            compile_objc_encoder(tmp_dir)
            print(f"Rendered preview keyframes -> {args.preview_frames} and verified ObjC AVAssetWriter compilation.")
            return 0

        encode_mp4(renderer, aac_path, total_dur, args.output, tmp_dir)
        print(f"SUCCESS: {args.output} ({args.output.stat().st_size:,} bytes, {total_dur:.2f}s)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
