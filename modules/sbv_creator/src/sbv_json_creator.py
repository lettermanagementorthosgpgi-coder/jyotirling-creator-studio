"""SBV-first Shorts research and JSON manifest builder."""
import json, os, re
from pathlib import Path
from .ai_providers import generate
from .quality_gate import validate_clip_text, find_near_duplicate_clips

TS = re.compile(r"^\s*(\d{1,2}):(\d{2}):(\d{2})[.,](\d{1,3})\s*,\s*(\d{1,2}):(\d{2}):(\d{2})[.,](\d{1,3})\s*$")
PROVIDERS = ("local", "openai")


def _sec(h,m,s,ms):
    return int(h)*3600 + int(m)*60 + int(s) + int(str(ms).ljust(3,"0")[:3])/1000

def parse_sbv(text):
    lines=text.replace("\ufeff","").replace("\r\n","\n").replace("\r","\n").split("\n")
    cues=[]; i=0
    while i<len(lines):
        if not lines[i].strip(): i+=1; continue
        match=TS.match(lines[i])
        if not match: raise ValueError(f"Invalid SBV timestamp at line {i+1}: {lines[i]!r}")
        v=match.groups(); start=_sec(*v[:4]); end=_sec(*v[4:])
        if end<=start: raise ValueError(f"SBV cue at line {i+1} ends before it starts.")
        i+=1; caption=[]
        while i<len(lines) and lines[i].strip(): caption.append(lines[i]); i+=1
        spoken="\n".join(caption).strip()
        if spoken: cues.append({"start":round(start,3),"end":round(end,3),"text":spoken})
    if not cues: raise ValueError("The SBV file contains no readable caption cues.")
    normalize_overlapping_cues(cues)
    validate_cues(cues)
    return cues

def normalize_overlapping_cues(cues):
    """Keep cue text and start times intact while removing timing overlaps.

    YouTube SBV exports can contain overlapping cue intervals. The Shorts
    renderer requires sequential subtitle intervals, so the earlier cue is
    ended exactly when the next cue begins. No caption text is discarded.
    """
    normalized = 0
    for number, (previous, current) in enumerate(zip(cues, cues[1:]), 1):
        if current["start"] < previous["start"]:
            raise ValueError("SBV cues are not in chronological order.")
        if current["start"] < previous["end"]:
            if current["start"] <= previous["start"]:
                raise ValueError(
                    f"Cannot safely normalize overlapping SBV cues near cue {number}: "
                    "two cues have the same or descending start time."
                )
            previous["end"] = round(current["start"], 3)
            if previous["end"] <= previous["start"]:
                raise ValueError(f"Overlap leaves SBV cue {number} with no display time.")
            normalized += 1
    if normalized:
        print(
            f"Normalized {normalized} overlapping SBV cue boundary/boundaries; "
            "all original caption text and cue start times were preserved.",
            flush=True,
        )
    return normalized

def validate_cues(cues):
    for n,c in enumerate(cues,1):
        if c["start"]<0 or c["end"]<=c["start"]: raise ValueError(f"Invalid cue timing at cue {n}.")
    for n,(a,b) in enumerate(zip(cues,cues[1:]),1):
        if b["start"]<a["start"]: raise ValueError("SBV cues are not in chronological order.")
        if b["start"]<a["end"]-0.05: raise ValueError(f"Overlapping SBV cues near cue {n}.")

def make_batches(cues, window_seconds=600):
    batches=[]; current=[]; window_start=cues[0]["start"]
    for cue in cues:
        if current and cue["start"]-window_start>=window_seconds:
            batches.append(current); current=[]; window_start=cue["start"]
        current.append(cue)
    if current: batches.append(current)
    if sum(map(len,batches))!=len(cues): raise AssertionError("Transcript batching lost SBV cues.")
    return batches

def make_candidate_windows(cues, window_seconds=360, step_seconds=180):
    """Create overlapping compact AI-review windows without truncating SBV cues.

    Any candidate up to 180 seconds can fit wholly inside a 360-second window
    when windows advance by 180 seconds. All original cue text is preserved.
    """
    if window_seconds <= 0 or step_seconds <= 0 or step_seconds > window_seconds:
        raise ValueError("Candidate window and step sizes must be positive; step cannot exceed window.")
    first, last = cues[0]["start"], cues[-1]["end"]
    windows = []
    start = first
    while start < last:
        end = start + window_seconds
        window = [cue for cue in cues if cue["start"] >= start and cue["end"] <= end]
        if window:
            windows.append(window)
        start += step_seconds
    covered = {id(cue) for window in windows for cue in window}
    if len(covered) != len(cues):
        missing = [cue for cue in cues if id(cue) not in covered]
        for cue in missing:
            windows.append([cue])
        covered = {id(cue) for window in windows for cue in window}
    if len(covered) != len(cues):
        raise AssertionError("Candidate windowing lost SBV cues.")
    return windows

def _json(raw):
    value=raw.strip(); fence=chr(96)*3
    if value.startswith(fence): value=value[len(fence):].lstrip()
    if value.lower().startswith("json"): value=value[4:].lstrip()
    if value.endswith(fence): value=value[:-len(fence)].rstrip()
    try: result=json.loads(value)
    except json.JSONDecodeError:
        a,b=value.find("{"),value.rfind("}")
        if a<0 or b<=a: raise ValueError("AI response did not contain JSON.")
        result=json.loads(value[a:b+1])
    if not isinstance(result,dict): raise ValueError("AI response must be a JSON object.")
    return result

def _generate_validated_json(primary_provider, prompt, required_key, validator):
    """Repair malformed JSON using the same selected AI provider."""
    errors = []
    provider = primary_provider
    for attempt in range(3):
        raw = ""
        try:
            raw, model, _usage = generate(provider, prompt)
            payload = _json(raw)
            if required_key not in payload or not isinstance(payload[required_key], list):
                raise ValueError(f"Missing required array: {required_key}")
            validator(payload)
            if attempt:
                print(f"{provider}: JSON repair succeeded on attempt {attempt}.", flush=True)
            return payload, model, provider
        except Exception as exc:
            errors.append(f"{provider} attempt {attempt + 1}: {type(exc).__name__}: {exc}")
            if attempt == 2:
                break
            print(f"{provider}: invalid JSON/schema; repair {attempt + 1}/2.", flush=True)
            prompt = (
                "Repair the response below. Return only one valid JSON object matching "
                f"the original task schema with top-level array '{required_key}'. "
                "Do not omit required fields or add commentary.\n"
                f"Original task and schema:\n{prompt}\nValidation error: {exc}\n"
                f"Invalid response:\n{str(raw)[:16000]}"
            )
    raise RuntimeError("AI JSON/schema validation failed after two repairs: " + " | ".join(errors)[:3000])
def _prompt(batch, number, total, minimum, maximum, simple=False):
    transcript = json.dumps(batch, ensure_ascii=False, separators=(',', ':'))
    if simple:
        return f'''आप हिंदी आध्यात्मिक प्रवचन के Shorts संपादक हैं। दिए गए SBV cues में से अधिकतम 2 पूरे, स्वतंत्र विचार चुनें।
केवल दिए गए शब्द और timestamps लें। कुछ न गढ़ें। 50 से 180 सेकंड का अंश हो; शुरुआत और अंत पूरा वाक्य/विचार हो।
अधूरा वाक्य, बीच में कटा विचार, अस्पष्ट संदर्भ या दोहराव न चुनें। योग्य अंश न मिले तो खाली candidates दें।
उत्तर केवल JSON हो: {{"candidates":[{{"start_seconds":120.0,"end_seconds":190.0,"title":"हिंदी शीर्षक","description":"सटीक सार","reason":"पूरा और उपयोगी क्यों है","complete_thought":true,"confidence":0.9}}]}}
समय cues की वास्तविक सीमा से ही लें। complete_thought केवल पूरे विचार पर true करें। confidence 0 से 1 तक।
भाग {number}/{total}. Cues: {transcript}'''
    return f'''You are an expert Hindi spiritual-discourse Shorts editor. Analyze every supplied timestamped SBV cue in batch {number}/{total}.
SBV is the only authority for spoken words. Never invent, paraphrase, rewrite, or add speech.
Find up to 4 complete, self-contained clips of {minimum}-{maximum} seconds. Start and end only at natural sentence/thought boundaries; include necessary setup and conclusion. Never cut an unfinished sentence or idea. Reject context-dependent fragments and duplicates.
Prioritize genuine knowledge and practical usefulness to viewers, then audience relevance, clear explanation, fresh perspective, memorable presentation and an engaging hook. Do not optimize only for virality. Never invent scripture, quotations, dialogue, or religious context. If context is uncertain, do not select it.
Return ONLY JSON: {{"candidates":[{{"start_seconds":120.0,"end_seconds":190.0,"title":"Hindi title","description":"Accurate concise description","reason":"Why complete, accurate and useful","scores":{{"hook":0.8,"audience_relevance":0.8,"discussion_potential":0.6,"accurate_knowledge":1.3,"practical_usefulness":1.4,"new_perspective":0.9,"complete_thought":1.0,"clarity":0.7,"creativity":0.7,"duration_fit":0.4}}}}]}}
Each score must be between 0 and its maximum: hook 1.25, audience_relevance 1.00, discussion_potential 0.75, accurate_knowledge 1.50, practical_usefulness 1.50, new_perspective 1.00, complete_thought 1.00, clarity 0.75, creativity 0.75, duration_fit 0.50. Their sum is the score out of 10. Never inflate scores. A candidate must score at least 8/10, and complete_thought must be 1.0. Do not output subtitles; Python reconstructs them verbatim from SBV. Use exact cue-boundary timestamps from the supplied transcript.
Transcript cues: {transcript}'''
def _candidate(item,cues,provider,minimum,maximum):
    try: start=round(float(item["start_seconds"]),3); end=round(float(item["end_seconds"]),3); score=float(item.get("quality_score",10))
    except (KeyError,TypeError,ValueError): return None
    if end-start<minimum or end-start>maximum or score<8: return None
    if not any(abs(c["start"]-start)<=0.25 for c in cues): return None
    if not any(abs(c["end"]-end)<=0.25 for c in cues): return None
    title=str(item.get("title","")).strip(); desc=str(item.get("description","")).strip(); reason=str(item.get("reason","")).strip()
    if not title or not desc or not reason: return None
    if provider == "local":
        try: confidence=float(item.get("confidence",0))
        except (TypeError,ValueError): return None
        if item.get("complete_thought") is not True or not 0.75 <= confidence <= 1.0: return None
        scores={"complete_thought":1.0,"confidence":confidence}
        score=round(8.0+confidence*2.0,2)
        return {"start_seconds":start,"end_seconds":end,"title":title[:100],
                "description":desc[:1200],"quality_score":score,"scores":scores,
                "reason":reason[:1000],"provider":provider}
    scores=item.get("scores", {})
    if not isinstance(scores,dict): return None
    limits={"hook":1.25,"audience_relevance":1.0,"discussion_potential":0.75,"accurate_knowledge":1.5,
            "practical_usefulness":1.5,"new_perspective":1.0,"complete_thought":1.0,"clarity":0.75,
            "creativity":0.75,"duration_fit":0.5}
    try:
        normalized={k:float(scores[k]) for k in limits}
    except (KeyError,TypeError,ValueError):
        return None
    if any(v<0 or v>limits[k] for k,v in normalized.items()): return None
    score=round(sum(normalized.values()),2)
    if score<8 or normalized["complete_thought"]<1.0: return None
    return {"start_seconds":start,"end_seconds":end,"title":title[:100],"description":desc[:1200],
            "quality_score":score,"scores":normalized,"reason":reason[:1000],"provider":provider}

def _subtitles(cues,start,end):
    out=[]
    for c in cues:
        left=max(start,c["start"]); right=min(end,c["end"])
        if right<=left or not c["text"].strip(): continue
        out.append({"start_seconds":round(max(0,left-start),3),"end_seconds":round(max(0,right-start),3),"text":c["text"]})
    return out

def _select(candidates,count):
    groups={}
    for item in candidates: groups.setdefault((round(item["start_seconds"],1),round(item["end_seconds"],1)),[]).append(item)
    merged=[]
    for items in groups.values():
        best=max(items,key=lambda x:x["quality_score"]); reviewers=sorted({x["provider"] for x in items})
        merged.append({**best,"reviewers":reviewers,"quality_score":round(min(10,best["quality_score"]+0.25*(len(reviewers)-1)),2)})
    merged.sort(key=lambda x:(x["quality_score"],len(x["reviewers"])),reverse=True)
    chosen=[]; seen_titles=set()
    for item in merged:
        s,e=item["start_seconds"],item["end_seconds"]
        title_key=re.sub(r"\W+","",item["title"].casefold())
        if not title_key or title_key in seen_titles: continue
        if any(s<old["end_seconds"] and e>old["start_seconds"] for old in chosen): continue
        chosen.append(item); seen_titles.add(title_key)
        if len(chosen)>=count: break
    return chosen

def _review_and_repair(selected, cues, minimum, maximum, provider='openai'):
    """Review one Short per AI request so a small local model handles a narrow task."""
    current = [dict(x) for x in selected]
    last_issues = []
    for cycle in range(1, 4):
        repaired = []
        all_approved = True
        for index, item in enumerate(current, 1):
            clip = [c for c in cues if c['end'] > item['start_seconds'] and c['start'] < item['end_seconds']]
            review_item = {'start_seconds': item['start_seconds'], 'end_seconds': item['end_seconds'],
                           'title': item['title'], 'description': item['description'], 'transcript_cues': clip}
            prompt = f'''आप अंतिम गुणवत्ता जाँचकर्ता हैं। केवल इस एक Short को उसके मूल SBV cues से जाँचें।
जाँचें: अवधि 50-180 सेकंड, शुरुआत और अंत पर पूरा विचार, बोले गए शब्दों के प्रति निष्ठा, उपयोगी विषय और कोई गढ़ा हुआ संदर्भ नहीं।
पूरा और सही हो तभी approved true करें। अन्यथा false और स्पष्ट कारण दें। बोले गए शब्द न बदलें।
उत्तर केवल JSON हो: {{"reviews":[{{"index":1,"approved":true,"issues":[],"revised_title":null,"revised_description":null,"revised_start_seconds":null,"revised_end_seconds":null}}]}}
Short: {json.dumps(review_item, ensure_ascii=False, separators=(',', ':'))}'''
            def validate_one(payload):
                reviews = payload['reviews']
                if len(reviews) != 1 or not isinstance(reviews[0], dict):
                    raise ValueError('Expected exactly one Short review.')
                if reviews[0].get('index') != 1 or not isinstance(reviews[0].get('approved'), bool):
                    raise ValueError('Review must contain index 1 and a boolean approved value.')
            payload, model, _used_provider = _generate_validated_json(provider, prompt, 'reviews', validate_one)
            review = payload['reviews'][0]
            updated = dict(item)
            if review.get('revised_title'):
                updated['title'] = str(review['revised_title']).strip()[:100]
            if review.get('revised_description'):
                updated['description'] = str(review['revised_description']).strip()[:1200]
            ps, pe = review.get('revised_start_seconds'), review.get('revised_end_seconds')
            if ps is not None and pe is not None:
                try:
                    ps, pe = round(float(ps), 3), round(float(pe), 3)
                except (TypeError, ValueError):
                    ps, pe = -1, -1
                if (minimum <= pe - ps <= maximum and
                    any(abs(c['start'] - ps) <= 0.001 for c in cues) and
                    any(abs(c['end'] - pe) <= 0.001 for c in cues)):
                    updated['start_seconds'], updated['end_seconds'] = ps, pe
                else:
                    review['approved'] = False
                    review.setdefault('issues', []).append('Suggested timestamps are not valid cue boundaries.')
            if review['approved'] is not True:
                all_approved = False
                last_issues.append({'short': index, 'cycle': cycle, 'issues': review.get('issues', [])})
            repaired.append(updated)
        if all_approved:
            for i, left in enumerate(repaired):
                for right in repaired[i+1:]:
                    if left['start_seconds'] < right['end_seconds'] and right['start_seconds'] < left['end_seconds']:
                        raise RuntimeError('AI-approved Shorts overlap after review; refusing to publish.')
            return repaired, cycle, last_issues, provider
        current = repaired
    raise RuntimeError('One or more Shorts failed three per-Short review cycles. Manifest publication is blocked. ' +
                       json.dumps(last_issues, ensure_ascii=False)[:3000])

def _create_manifest_ai(sbv_path,output_path,count=10,minimum=50,maximum=180,provider="openai"):
    path=Path(sbv_path)
    cues=parse_sbv(path.read_text(encoding="utf-8-sig"))
    batches=(make_candidate_windows(cues,window_seconds=int(os.getenv("SBV_LOCAL_WINDOW_SECONDS","300")),step_seconds=int(os.getenv("SBV_LOCAL_STEP_SECONDS","150"))) if provider == "local" else make_batches(cues,int(os.getenv("SBV_BATCH_SECONDS","600"))))
    if provider == "openai" and not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is required for the OpenAI provider.")

    candidates=[]
    failures=[]
    reviewed_batches=0
    for n,batch in enumerate(batches,1):
        print(f"Reviewing complete transcript batch {n}/{len(batches)} ({len(batch)} cues) with AI provider.",flush=True)
        try:
            def validate_candidate_payload(payload):
                items = payload["candidates"]
                if not isinstance(items, list):
                    raise ValueError("AI candidates must be a list.")
                if any(not isinstance(item, dict) for item in items):
                    raise ValueError("Every AI candidate must be a JSON object.")
            payload,model,_used_provider=_generate_validated_json(
                provider,
                _prompt(batch,n,len(batches),minimum,maximum,simple=(provider == "local")),
                "candidates",
                validate_candidate_payload,
            )
            items=payload["candidates"]
            accepted=0
            for item in items:
                if isinstance(item,dict):
                    found=_candidate(item,batch,provider,minimum,maximum)
                    if found:
                        found["model"]=model
                        candidates.append(found)
                        accepted+=1
            reviewed_batches+=1
            print(f"{provider} ({model}): {accepted} candidate(s).",flush=True)
        except Exception as exc:
            message=f"{provider} batch {n}: {type(exc).__name__}: {exc}"
            failures.append(message)
            print("WARNING: "+message,flush=True)
            break

    if failures or reviewed_batches != len(batches):
        report={"sbv_file":path.name,"cue_count":len(cues),"batch_count":len(batches),
                "reviewed_batch_count":reviewed_batches,"providers":[provider],
                "candidate_count":len(candidates),"selected_count":0,
                "warnings":failures,"status":"incomplete_ai_review"}
        Path("sbv_review_report.json").write_text(
            json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8"
        )
        raise RuntimeError(
            "AI provider review incomplete; manifest generation and publishing are blocked. "
            + (" | ".join(failures[:8]) if failures else "Not all transcript batches were reviewed.")
        )
    if not candidates:
        raise RuntimeError("No valid candidates after selected AI provider reviewed every batch.")
    # Independent deterministic gate: do not trust model self-scoring alone.
    eligible=[]
    rejected=[]
    for item in candidates:
        issues=validate_clip_text(cues,item["start_seconds"],item["end_seconds"])
        if issues:
            rejected.append({"title":item["title"],"start_seconds":item["start_seconds"],
                             "end_seconds":item["end_seconds"],"issues":issues})
        else:
            eligible.append(item)
    duplicate_pairs=find_near_duplicate_clips(eligible,cues)
    duplicate_losers=set()
    for left,right in duplicate_pairs:
        # Keep the stronger candidate; never discard both members of a duplicate pair.
        loser = right if eligible[left]["quality_score"] >= eligible[right]["quality_score"] else left
        duplicate_losers.add(loser)
    deduplicated=[]
    for idx,item in enumerate(eligible):
        if idx in duplicate_losers:
            rejected.append({"title":item["title"],"start_seconds":item["start_seconds"],
                             "end_seconds":item["end_seconds"],
                             "issues":["Transcript substantially duplicates a higher-ranked candidate."]})
        else:
            deduplicated.append(item)
    selected=_select(deduplicated,count)
    if not selected:
        report={"sbv_file":path.name,"cue_count":len(cues),"batch_count":len(batches),
                "reviewed_batch_count":reviewed_batches,"providers":[provider],
                "candidate_count":len(candidates),"eligible_candidate_count":len(deduplicated),
                "selected_count":0,"deterministic_rejections":rejected,
                "status":"no_candidates_passed_deterministic_quality_gate"}
        Path("sbv_review_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        raise RuntimeError("No candidates passed the independent transcript completeness and duplicate checks.")
    selected,review_cycles,review_issues,final_provider=_review_and_repair(
        selected,cues,minimum,maximum,provider=provider
    )
    final_rejections=[]
    for item in selected:
        issues=validate_clip_text(cues,item["start_seconds"],item["end_seconds"])
        if issues:
            final_rejections.append({"title":item["title"],"issues":issues})
    if final_rejections:
        raise RuntimeError("Final review proposed Shorts that failed deterministic transcript checks; publishing blocked: "
                           +json.dumps(final_rejections,ensure_ascii=False)[:2500])
    shorts=[]
    for item in selected:
        subs=_subtitles(cues,item["start_seconds"],item["end_seconds"])
        if not subs:
            raise RuntimeError("Selected clip has no SBV subtitles; refusing empty captions.")
        shorts.append({"start_seconds":item["start_seconds"],"end_seconds":item["end_seconds"],
                       "title":item["title"],"description":item["description"],"subtitles":subs})
    manifest={"shorts":shorts}
    Path(output_path).write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    report={"sbv_file":path.name,"cue_count":len(cues),"batch_count":len(batches),
            "reviewed_batch_count":reviewed_batches,"providers":[provider],
            "final_review_provider":final_provider,"final_review_cycles":review_cycles,
            "candidate_count":len(candidates),"eligible_candidate_count":len(deduplicated),
            "deterministic_rejections":rejected,"selected_count":len(shorts),
            "selected":[{k:x[k] for k in ("start_seconds","end_seconds","title","quality_score","scores","reason","reviewers")} for x in selected],
            "warnings":review_issues}
    Path("sbv_review_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"Manifest ready: {len(shorts)} Shorts from all {len(cues)} SBV cues, reviewed by the selected AI provider.",flush=True)
    return manifest



def create_manifest(sbv_path, output_path, count=10, minimum=50, maximum=180):
    """Try small-task local Ollama first, then OpenAI, then deterministic Python."""
    path = Path(sbv_path)
    cues = parse_sbv(path.read_text(encoding="utf-8-sig"))
    ai_failures = []

    for provider in ("local", "openai"):
        try:
            print(f"Starting Shorts semantic research with provider: {provider}.", flush=True)
            manifest = _create_manifest_ai(
                sbv_path, output_path, count=count, minimum=minimum,
                maximum=maximum, provider=provider
            )
            report_path = Path("sbv_review_report.json")
            report = {}
            if report_path.exists():
                try:
                    report = json.loads(report_path.read_text(encoding="utf-8"))
                except Exception:
                    report = {}
            report["mode"] = f"{provider}_success"
            report["ai_used"] = True
            report["ai_provider"] = provider
            report["human_semantic_review_required"] = True
            report["fallback_used"] = False
            report_path.write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            print(f"Manifest created using {provider}: {len(manifest['shorts'])} Shorts.", flush=True)
            return manifest
        except Exception as ai_error:
            message = f"{provider}: {type(ai_error).__name__}: {str(ai_error)[:1200]}"
            ai_failures.append(message)
            print(f"AI provider {provider} failed; moving to next fallback. {message}", flush=True)

    from .deterministic_fallback import build_fallback_manifest
    manifest, report = build_fallback_manifest(
        cues, count=count, minimum=minimum, maximum=maximum
    )
    report["ai_used"] = False
    report["fallback_used"] = True
    report["ai_failure"] = " | ".join(ai_failures)[:3000]
    report["mode"] = "deterministic_fallback_after_openai_and_local_ai_failure"
    Path(output_path).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    Path("sbv_review_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"Deterministic fallback manifest ready: {len(manifest['shorts'])} Shorts. "
        "Human semantic review is required before publishing.",
        flush=True,
    )
    return manifest
