#!/usr/bin/env python3
"""Public yes/no harness — consistency check for Kai decisions."""
import argparse, json, sys, time, urllib.error, urllib.request

RETRY = {429, 500, 502, 503, 529}

def ask(url, key, state, questions, options, tries=6, timeout=300):
    body = {"model": "kai", "state": state, "questions": questions, "options": options}
    raw = json.dumps(body).encode()
    headers = {"Content-Type": "application/json"}
    if key: headers["Authorization"] = "Bearer " + key
    err = "no attempt"
    for attempt in range(tries):
        t = time.time()
        try:
            req = urllib.request.Request(url + "/v1/decisions", data=raw, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r).get("probabilities"), int((time.time()-t)*1000), None
        except urllib.error.HTTPError as e:
            err = "HTTP " + str(e.code)
            if e.code not in RETRY: return None, int((time.time()-t)*1000), err
        except Exception as e:
            err = str(e)
        time.sleep(min(2**attempt, 30))
    return None, 0, err

def main():
    ap = argparse.ArgumentParser(description="Public yes/no harness for Kai decisions")
    ap.add_argument("--url", required=True)
    ap.add_argument("--key", default="")
    ap.add_argument("--question")
    ap.add_argument("--options")
    ap.add_argument("--questions-file")
    ap.add_argument("--options-file")
    ap.add_argument("--state", default="yes_no_harness")
    ap.add_argument("--trials", type=int, default=3)
    ap.add_argument("--out", default="yes_no_results.jsonl")
    args = ap.parse_args()

    questions = []
    options_list = []

    if args.question:
        questions.append(args.question)
        o = args.options
        options_list.append(json.loads(o) if o else ["yes","no"])
    elif args.questions_file:
        with open(args.questions_file, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line: continue
                q = json.loads(line)
                questions.append(q["question"])
                options_list.append(q.get("options", ["yes","no"]))
    else:
        ap.error("either --question or --questions-file is required")

    results = []
    all_yes = True

    for i, (question, options) in enumerate(zip(questions, options_list)):
        trial_answers = []
        trial_ms = []
        for trial in range(args.trials):
            state = args.state + "-q" + str(i) + "-t" + str(trial)
            probs, ms, err = ask(args.url, args.key, state, [question], [options])
            if err or probs is None:
                results.append({"q": i, "question": question[:100], "trial": trial,
                              "consistent": False, "error": err or "no probabilities"})
                all_yes = False
                continue
            top_idx = max(range(len(probs)), key=lambda j: probs[j])
            trial_answers.append(top_idx)
            trial_ms.append(ms)

        if len(trial_answers) == args.trials and all(a == trial_answers[0] for a in trial_answers):
            decision = "yes"; consistent = True
        else:
            decision = "no"; consistent = False; all_yes = False

        results.append({"q": i, "question": question[:100], "options": options,
            "chosen_option": trial_answers[0] if trial_answers else None,
            "chosen_option_text": options[trial_answers[0]] if trial_answers else None,
            "trial_answers": trial_answers, "trial_ms": trial_ms,
            "consistent": consistent, "decision": decision})
        top_text = options[trial_answers[0]] if trial_answers else "?"
        print("q%d: %s — '%s...' → option %d (%s), %s ms" % (i, decision, question[:60],
              trial_answers[0] if trial_answers else -1, top_text, trial_ms))

    yes_count = sum(1 for r in results if r.get("decision") == "yes")
    print("
" + "=" * 50)
    print("Summary: %d/%d questions consistent (yes)" % (yes_count, len(results)))
    print("Overall: " + ("YES — all consistent" if all_yes else "NO — some inconsistent"))

    with open(args.out, "w", encoding="utf-8") as f:
        for r in results: f.write(json.dumps(r, ensure_ascii=False) + "
")
    print("Results written to " + args.out)
    return 0 if all_yes else 1

if __name__ == "__main__":
    sys.exit(main())
