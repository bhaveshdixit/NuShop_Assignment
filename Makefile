.PHONY: import eval eval500 eval100 test
import:
	python -m src.ingest
eval:
	python -m eval.run
test:
	python -m unittest discover -s tests -v

eval500:
	python -m eval.large.generate
	python -m eval.large.run

eval100:
	python -m eval.large.generate_outscope
	python -m eval.large.run --case-file eval/large/out_of_scope.jsonl --output eval/large/out_of_scope_results.json
