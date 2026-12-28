from backend.quiz import make_quiz as make_quiz_pipeline

if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser()
    parser.add_argument("topic")
    parser.add_argument("--num-questions", type=int, default=3)
    args = parser.parse_args()
    print(json.dumps(make_quiz_pipeline(args.topic, args.num_questions), ensure_ascii=False, indent=2))
