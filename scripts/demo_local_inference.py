"""Run one evidence-backed and one unanswerable local-model example."""
import argparse
import asyncio
import ctypes
import json
import os
from pathlib import Path

from aether.cedar import RULES, passage
from aether.providers import CompletionRequest
from aether.providers.local import LocalLlamaProvider


def peak_memory_mib():
    if os.name != 'nt':
        return None

    class ProcessMemoryCounters(ctypes.Structure):
        _fields_ = [
            ('cb', ctypes.c_ulong), ('PageFaultCount', ctypes.c_ulong),
            ('PeakWorkingSetSize', ctypes.c_size_t), ('WorkingSetSize', ctypes.c_size_t),
            ('QuotaPeakPagedPoolUsage', ctypes.c_size_t), ('QuotaPagedPoolUsage', ctypes.c_size_t),
            ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t), ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
            ('PagefileUsage', ctypes.c_size_t), ('PeakPagefileUsage', ctypes.c_size_t),
            ('PrivateUsage', ctypes.c_size_t),
        ]

    counters = ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    process = kernel32.GetCurrentProcess()
    psapi = ctypes.WinDLL('psapi', use_last_error=True)
    psapi.GetProcessMemoryInfo.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ProcessMemoryCounters), ctypes.c_ulong,
    ]
    psapi.GetProcessMemoryInfo.restype = ctypes.c_int
    if not psapi.GetProcessMemoryInfo(process, ctypes.byref(counters), counters.cb):
        raise ctypes.WinError(ctypes.get_last_error())
    return {
        'peak_working_set_mib': round(counters.PeakWorkingSetSize / 1024**2, 1),
        'peak_pagefile_usage_mib': round(counters.PeakPagefileUsage / 1024**2, 1),
    }


def main():
    default_path = Path(os.environ.get('AETHER_MODEL_PATH', '')) if os.environ.get('AETHER_MODEL_PATH') else (
        Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'Aether' / 'models' /
        'qwen2.5-1.5b-instruct-q4_k_m.gguf'
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, default=default_path)
    args = parser.parse_args()
    provider = LocalLlamaProvider(args.model, n_ctx=2048, n_gpu_layers=0)
    if not provider.ready:
        parser.error(provider.readiness_error)

    student = next(rule for rule in RULES if rule['id'] == 'gpu_student')
    evidence = f"[{student['passage_ids']['v1']}] {passage('v1', student)}"
    system = (
        'Answer using only the handbook evidence below. If it does not contain the answer, '
        "reply exactly: I don't know based on the provided source.\n\n" + evidence
    )
    examples = [
        ('answerable', 'What is the GPU reservation for students?', '2 hours'),
        ('unanswerable', 'What GPA is required to renew a scholarship?', "I don't know based on the provided source."),
    ]
    observations = []
    for label, question, expected in examples:
        result = asyncio.run(provider.complete_chat(CompletionRequest(
            version='v1', system=system, question=question, temperature=0, max_tokens=64,
        )))
        matches = expected.casefold() in result.text.casefold()
        observations.append({
            'case': label,
            'question': question,
            'expected': expected,
            'answer': result.text,
            'expected_content_observed': matches,
            'prompt_tokens': result.prompt_tokens,
            'completion_tokens': result.completion_tokens,
            'finish_reason': result.finish_reason,
        })
    print(json.dumps({
        'provider': provider.model_name,
        'model_path': str(args.model.resolve()),
        'examples': observations,
        'peak_process_memory': peak_memory_mib(),
        'quality_note': 'Expected-content checks are a small manual demonstration, not a quality benchmark.',
    }, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
