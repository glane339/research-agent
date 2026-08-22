"""Command-line entry point for one bounded research run."""

import argparse
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path

from .config import ResearchConfig
from .controller import SYSTEM_PROMPT, ResearchController
from .ollama import OllamaClient
from .persistence import RunPersistence
from .provenance import collect_repo_identity
from .retrieval import SafeRetriever
from .search import GitHubRepositorySearch, OpenAlexSearch, TechnicalSearch


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run bounded local technical research."
    )
    parser.add_argument("question", help="Technical research question")
    parser.add_argument(
        "--max-iterations", type=int, help="Maximum model reasoning iterations"
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    config = ResearchConfig()
    if args.max_iterations is not None:
        if args.max_iterations < 1:
            raise SystemExit("--max-iterations must be at least 1")
        config = replace(config, max_iterations=args.max_iterations)
    client = OllamaClient(
        config.ollama_url,
        config.model,
        timeout_seconds=config.model_timeout_seconds,
        options=config.generation_options(),
    )
    provenance = {
        "repo": collect_repo_identity(Path.cwd()),
        "model_identity": client.describe_model(),
        "system_prompt_sha256": sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest(),
    }
    persistence = RunPersistence(config.output_dir, asdict(config), provenance)
    controller = ResearchController(
        client,
        TechnicalSearch([OpenAlexSearch(), GitHubRepositorySearch()]),
        SafeRetriever(config.max_retrieval_bytes, config.request_timeout_seconds),
        config,
        observer=persistence,
    )
    try:
        state = controller.run(args.question)
    except BaseException as error:
        persistence.abort(f"{type(error).__name__}: {error}")
        raise
    paths = persistence.finalize(state)
    print(f"Report: {paths.report_path}")
    print(f"Log: {paths.log_path}")
