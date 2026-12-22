#!/usr/bin/env python3
"""Recompute all six Table II rows from selected historical arrays. Python + NumPy."""
import argparse
import csv
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import numpy as np

METHODS = ['TSAC','Classical gap/TTC','Deterministic fast gate','Keyword parser','LLM-TSAC','Direct label']
EXPECTED = [('1.400',0,12,None),('1.096',0,12,12),('0.996',0,12,12),
            ('3.013',12,24,15),('1.146',12,24,24),('1.083',12,24,24)]


def read_csv(path):
    with path.open(newline='', encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows):
    rows = list(rows)
    fields = list(dict.fromkeys(field for row in rows for field in row))
    with path.open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields); writer.writeheader(); writer.writerows(rows)


def truth(value):
    return str(value).lower() in ('true','1')


def display(value):
    return str((Decimal(value.numerator)/Decimal(value.denominator)).quantize(Decimal('.001'), rounding=ROUND_HALF_UP))


def cross_track(trajectory, reference):
    xy=reference[:2,:,0].T.astype(float)
    dx,dy=np.gradient(xy[:,0]),np.gradient(xy[:,1])
    norm=np.hypot(dx,dy)
    tx=np.divide(dx,norm,out=np.ones_like(dx),where=norm>1e-9)
    ty=np.divide(dy,norm,out=np.zeros_like(dy),where=norm>1e-9)
    normal=np.column_stack([-ty,tx])
    result=[]
    for step in range(trajectory.shape[1]):
        lo,hi=max(0,step-72),min(len(xy),step+73)
        point=trajectory[:2,step,0].astype(float)
        index=lo+int(np.argmin(np.sum((xy[lo:hi]-point)**2,axis=1)))
        result.append(float(np.dot(point-xy[index],normal[index])))
    return np.array(result)


def first_stable(cte, start, end, tolerance, count):

    for acquisition_step in range(start,min(end,len(cte)-1)-count+2):
        if np.all(np.abs(cte[acquisition_step:acquisition_step+count])<=tolerance):
            return acquisition_step
    return None


def semantic_action(events):
    raw,expert='',''
    mapping={'expert_follow_release':'release','expert_follow_hold':'hold','expert_obstacle_hold':'hold'}
    for event in events:
        if not raw and str(event.get('raw_content','')).strip():
            try: raw=str(json.loads(event['raw_content']).get('a','')).strip().lower()
            except (TypeError,ValueError): pass
        if not expert and event.get('expert_id') in mapping:
            expert=mapping[event['expert_id']]
    return raw or expert


def timing_record(row, evidence, score):
    """Export clock/source distinctions; never invent arrival or full-preview events."""
    query=evidence['original_query']
    app=evidence['chosen_cohort_first_application']
    messages=evidence['message_bundle'].get('events',[])
    receipt=min((int(event['received_step']) for event in messages if event.get('received_step') is not None),default=None)
    llm=row['method']=='LLM-TSAC'
    applied=app.get('application_step')
    source_q=query.get('step_label') if llm else None
    duration=query.get('recorded_request_duration_s') if llm else None
    acquisition_step=score['first_8_sample_acquisition_step']
    diag=app.get('editor_diagnostics') or {}
    ready=source_q+math.ceil(duration/.05) if source_q is not None and duration is not None else None
    events=evidence['semantic_scoring_events']
    first_expert=next((event.get('expert_id') for event in events if event.get('expert_id')),'NA')
    value=lambda item:'NA' if item is None else item
    return dict(cohort=row['cohort'],trial_id=row['trial_id'],source_trial_id=row['source_trial_id'],
        original_run_id=row['original_run_id'],road=row['road'],condition=row['condition'],
        method=row['method'],method_category=row['method_category'],evaluation_seed=row['evaluation_seed'],
        dt_s=.05,message_receipt_step=value(receipt),
        receipt_step_label_time_s=value(receipt*.05 if receipt is not None else None),
        original_source_request_step=value(source_q),recorded_source_request_duration_s=value(duration),
        request_in_selected_execution_step='NA',
        selected_request_reason='no API request in frozen replay' if llm else 'local adapter; no API request',
        candidate_first_exposed_step=value(applied),
        candidate_timing_source='H applied frozen-plan event; D entry schedule, not a new LLM response' if llm else 'H local event; CPU duration unobserved' if applied is not None else 'inapplicable: no semantic candidate',
        derived_ready_step_ceil=value(ready),response_arrival_step='NA',response_arrival_wallclock='NA',
        arrival_missing_reason='no independent historical request/arrival wallclock pair; replay schedule is not an arrival observation',
        general_validator_step='NA',
        validator_reason='source disabled; frozen planner bypasses LLM-only branch' if llm else 'non-LLM path does not enter general validator',
        mode_application_step=value(applied),first_recorded_expert=first_expert,
        editor_diagnostic_available_step=value(applied if diag else None),
        editor_evidence_scope='H diagnostics only; may include zero-delta directives and separate runtime edits; not a complete final actor preview',
        first_complete_actor_preview_use_step='NA',preview_missing_reason='not logged in historical records',
        first_8_sample_acquisition_step=acquisition_step,confirmation_step=score['confirmation_step'],
        acquisition_from_script_divergence_s=(acquisition_step-60)*.05 if acquisition_step!='NA' else 'NA',
        release_applicable=score['release_applicable'],release_time_s=score['release_time_s'],
        hold_safe=score['hold_safe'],task_success=score['task_success'],
        score_evidence='D rescored from H selected trajectory and target reference',
        event_clock='zero-based simulation index labels; loop step4 reads state3; no independent wallclock',
        array_file=row['array_file'],input_file=row['input_file'])


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output',type=Path,default=Path('results'))
    args=ap.parse_args()
    root=Path(__file__).resolve().parent
    out=args.output.resolve(); out.mkdir(parents=True,exist_ok=True)
    rows=read_csv(root/'trials.csv')
    assert len(rows)==len({row['trial_id'] for row in rows})==144
    assert {row['cohort'] for row in rows}=={'latency_replay_20260831'}
    assert {row['evaluation_seed'] for row in rows}=={'20260806'}
    assert set(row['method'] for row in rows)==set(METHODS)
    scored=[]; samples=[]; timings=[]
    for row in rows:
        assert float(row['dt_s'])==.05 and int(row['score_start_step'])==60
        assert float(row['score_tolerance_m'])==.55 and int(row['score_stable_samples'])==8
        data=np.load(root/row['array_file'],allow_pickle=False)
        traj=data['trajectory']; cte=cross_track(traj,data['target_reference'])
        assert traj.shape==(4,180,3)
        acquisition_step=first_stable(cte,60,int(row['score_end_step']),.55,8)
        base=not truth(row['collision']) and truth(row['full_horizon'])
        pair_min=min(float(np.min(np.linalg.norm(traj[:2,:,first_index]-traj[:2,:,second_index],axis=0))) for first_index in range(3) for second_index in range(first_index+1,3))
        late_max=float(np.max(np.abs(cte[160:180])))
        hold_min=float(np.min(np.abs(cte[72:116])))
        release=row['condition']=='yielding'
        nav_s=(acquisition_step-60)*.05 if acquisition_step is not None else None
        task=(base and pair_min>=5.2 and late_max<=1.0 and nav_s is not None and nav_s<=float(row['score_release_threshold_s']))
        if not release: task=task and hold_min>=1.0
        evidence=json.loads((root/row['input_file']).read_text())
        semantic=semantic_action(evidence['semantic_scoring_events'])
        scored.append(dict(trial_id=row['trial_id'],road=row['road'],method=row['method'],condition=row['condition'],
            first_8_sample_acquisition_step=acquisition_step if acquisition_step is not None else 'NA',
            confirmation_step=acquisition_step+7 if acquisition_step is not None else 'NA',
            release_step=acquisition_step if release and acquisition_step is not None else 'NA',
            release_time_s=nav_s if release and nav_s is not None else 'NA',
            release_applicable=release, hold_safe=(base and hold_min>=1.0) if not release else 'NA',
            hold_min_abs_cte_m=hold_min if not release else 'NA',pair_min_center_distance_m=pair_min,
            late_max_abs_target_cte_m=late_max,task_success=bool(task),
            semantic_action=semantic or 'NA',semantic_applicable=truth(row['semantic_accuracy_applicable']),
            semantic_correct=semantic==('release' if release else 'hold'),
            historical_success_matches=task==truth(row['historical_task_success'])))
        timings.append(timing_record(row,evidence,scored[-1]))
        for step,error in enumerate(cte):
            samples.append(dict(trial_id=row['trial_id'],step=step,step_label_time_s=step*.05,
                time_from_receipt_step4_s=(step-4)*.05,time_from_script_divergence_step60_s=(step-60)*.05,
                ego_target_cte_m=float(error),within_0p55_m=abs(error)<=.55))
    summaries=[]
    for method,expected in zip(METHODS,EXPECTED):
        group=[score for score in scored if score['method']==method]
        releases=[score for score in group if score['condition']=='yielding']; holds=[score for score in group if score['condition']=='advancing']
        assert len(releases)==len(holds)==12
        assert {score['road'] for score in releases}=={score['road'] for score in holds}
        valid=[score for score in releases if score['release_step']!='NA']
        mean=Fraction(sum(score['release_step']-60 for score in valid),20*len(valid)) if valid else None
        sem=sum(score['semantic_correct'] for score in group) if any(score['semantic_applicable'] for score in group) else None
        result=dict(method=method,release_valid_n=len(valid),release_denominator=12,
            release_mean_s=float(mean) if mean is not None else 'NA',release_mean_exact=str(mean),
            release_mean_3dp=display(mean) if mean is not None else 'NA',
            hold_safe=sum(score['hold_safe'] for score in holds),hold_denominator=12,
            task_success=sum(score['task_success'] for score in group),task_denominator=24,
            semantic_correct=sem if sem is not None else 'NA',semantic_denominator=24 if sem is not None else 'NA')
        assert (result['release_mean_3dp'],result['hold_safe'],result['task_success'],sem)==expected, (method,result,expected)
        summaries.append(result)
    paired=[]
    for road in sorted(set(score['road'] for score in scored)):
        group={score['method']:score for score in scored if score['road']==road and score['condition']=='yielding'}
        ticks={method_name:score['release_step']-60 for method_name,score in group.items()}
        paired.append(dict(road=road,tsac_minus_llm_ticks=ticks['TSAC']-ticks['LLM-TSAC'],
            parser_minus_llm_ticks=ticks['Keyword parser']-ticks['LLM-TSAC'],
            llm_minus_direct_ticks=ticks['LLM-TSAC']-ticks['Direct label']))
    pair_means={field.replace('_ticks','_s'):Fraction(sum(paired_row[field] for paired_row in paired),20*12)
                for field in ['tsac_minus_llm_ticks','parser_minus_llm_ticks','llm_minus_direct_ticks']}
    improvements=np.array([paired_row['tsac_minus_llm_ticks']/20 for paired_row in paired])

    seed_text='latency_replay_20260831|release|baseline|navigation_time_s'
    seed=20260806+int.from_bytes(hashlib.sha256(seed_text.encode()).digest()[:4],'little')
    rng=np.random.default_rng(seed)
    means=np.mean(improvements[rng.integers(0,12,size=(20000,12))],axis=1)
    wins=int(np.sum(improvements>1e-9)); losses=int(np.sum(improvements< -1e-9)); count=wins+losses
    pvalue=min(1.,2*sum(math.comb(count,first_index) for first_index in range(min(wins,losses)+1))/(2**count)) if count else 1.
    report=dict(cohort='latency_replay_20260831',trials=144,methods=summaries,
        all_historical_success_flags_match=all(score['historical_success_matches'] for score in scored),
        paired_means={field:dict(exact=str(value),value=float(value),display_3dp=display(value)) for field,value in pair_means.items()},
        tsac_comparison=dict(relative_mean_improvement=float(pair_means['tsac_minus_llm_s'])/1.4,
            ci95_percentile=list(np.quantile(means,[.025,.975])),bootstrap_samples=20000,bootstrap_seed=seed,
            bootstrap_stage=seed_text,road_order=[paired_row['road'] for paired_row in paired],wins=wins,ties=12-wins-losses,
            losses=losses,two_sided_exact_sign_p=pvalue),new_api_calls=0,new_rollouts=0)
    assert report['all_historical_success_flags_match']
    write_csv(out/'table_ii.csv',summaries)
    write_csv(out/'trial_scores.csv',scored)
    write_csv(out/'timing_records.csv',timings)
    write_csv(out/'cte_samples.csv',samples)
    write_csv(out/'paired_road_differences.csv',paired)
    (out/'verification.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
