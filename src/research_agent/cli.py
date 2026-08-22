"""Command-line entry point for one bounded research run."""

import argparse
from dataclasses import asdict, replace

from .config import ResearchConfig
from .controller import ResearchController
from .ollama import OllamaClient
from .reporting import write_run_outputs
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
    controller = ResearchController(
        OllamaClient(config.ollama_url, config.model),
        TechnicalSearch([OpenAlexSearch(), GitHubRepositorySearch()]),
        SafeRetriever(config.max_retrieval_bytes, config.request_timeout_seconds),
        config,
    )
    state = controller.run(args.question)
    paths = write_run_outputs(state, config.output_dir, asdict(config))
    print(f"Report: {paths.report_path}")
    print(f"Log: {paths.log_path}")
