from agentlab.cli import build_parser


def test_parser_exposes_top_level_commands():
    parser = build_parser()

    init_args = parser.parse_args(["init"])
    matrix_args = parser.parse_args(["matrix", "generate", "--features", "rules,hooks", "--output", "exp.yaml"])
    run_args = parser.parse_args(["run", "experiment.yaml"])
    report_args = parser.parse_args(["report", "results/latest"])

    assert init_args.command == "init"
    assert matrix_args.command == "matrix"
    assert matrix_args.matrix_command == "generate"
    assert matrix_args.features == "rules,hooks"
    assert matrix_args.output == "exp.yaml"
    assert run_args.command == "run"
    assert run_args.experiment == "experiment.yaml"
    assert report_args.command == "report"
    assert report_args.results_dir == "results/latest"
