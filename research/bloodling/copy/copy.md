<!-- allow-numbers: 0 1 2 3 4 6 5.0 2.5 3.5 3999 -->

<!-- block: title -->
How we taught an open model a new language

<!-- block: answer_plain -->
How we trained an open model to write Blood, step by step, with charts and a film.

<!-- block: lede -->
For anyone curious how a model learns a language it barely knows. No machine-learning background needed.

<!-- block: answer -->
We took an open model and trained it on [Blood](https://github.com/anomalyco/blood), a brand new programming language. It went from **{{before}} to {{after}} of {{tasks}}** small tasks solved, one try each.

<!-- block: summary -->
- Out of the box, it solved {{before}}.
- Handed the manual, with time to think, it solved {{manual_think}}.
- After training, without the manual, it solved {{after}}.

<!-- block: chart_title -->
Tasks solved, out of {{tasks}}

<!-- block: bar_before -->
Out of the box

<!-- block: bar_manual -->
With the manual and time to think

<!-- block: bar_after -->
After training, no manual

<!-- block: chart_note -->
We call the trained model Bloodling. {{close}} test tasks are close to training material. On the other {{apart}} it goes {{apart_before}} to {{apart_after}}.

<!-- block: toc_title -->
Contents

<!-- block: credits_title -->
Credits

<!-- block: film_title -->
The film

<!-- block: film_note -->
AI video: Seedance 2.5. First frame: Seedream 5.0 Pro. Music: Lyria 3.5. Voice: Chatterbox (AI).

<!-- block: map_title -->
The whole process in one picture

<!-- block: map_1 -->
Write test tasks, and lock them away

<!-- block: map_2 -->
Try the model untouched

<!-- block: map_3 -->
Try handing it the manual

<!-- block: map_4 -->
Write training tasks, let the compiler mark answers

<!-- block: map_5 -->
Train

<!-- block: map_6 -->
Score on the test tasks

<!-- block: map_7 -->
Repeat with more examples

<!-- block: map_8 -->
Move on to whole programs

<!-- block: map_9 -->
Learn by trial and reward

<!-- block: map_loop -->
Steps 4 to 6 repeat. We did four rounds.

<!-- block: did -->
What we did

<!-- block: learned -->
What we learned

<!-- block: s1_title -->
Write the test first

<!-- block: s1_what -->
A test task is one question with hidden checks. Write these before any training. Otherwise you cannot tell learning from memorising.

<!-- block: s1_did -->
We wrote {{tasks}} tasks. {{algo_tasks}} are general puzzles and {{feature_tasks}} use Blood features. Topics were split into train and test before any task was written.

<!-- block: s1_learned -->
Keeping topics apart was not enough. A later reading found {{close}} test tasks too close to training material.

<!-- block: s1_box_a -->
Training topics

<!-- block: s1_box_a2 -->
the model learns from these

<!-- block: s1_box_b -->
Test topics

<!-- block: s1_box_b2 -->
kept apart, used only to score

<!-- block: s2_title -->
Try the model untouched

<!-- block: s2_what -->
Take a score before you change anything. Every later step has to beat it.

<!-- block: s2_did -->
We used [{{data.base_name}}](https://huggingface.co/thinkingmachines/Inkling-2-Small), an open model from Thinking Machines. Small is only its name. It has {{params_total}} billion parameters, {{params_active}} billion active at a time.

<!-- block: s2_learned -->
Out of the box it solved {{before}} of {{tasks}}. It guesses from other languages, and the compiler says no.

<!-- block: grid_before -->
Out of the box: {{before}} solved. One dot is one task.

<!-- block: s3_title -->
Try handing it the manual

<!-- block: s3_what -->
The cheap alternative to training: paste the language manual into every question. Try this first.

<!-- block: s3_did -->
We pasted in a {{manual_chars}}-character [language guide](https://github.com/chimera-defi/blood-finetune/blob/main/GUIDE.md). We ran it answering at once, and again with time to think. That last run used a hosted service, not the same setup.

<!-- block: s3_learned -->
The manual helps a lot. But the model has to read it again for every answer.

<!-- block: s3_bar_a -->
No manual, answers at once

<!-- block: s3_bar_b -->
Manual, answers at once

<!-- block: s3_bar_c -->
Manual, time to think

<!-- block: s4_title -->
Write training tasks, let the compiler mark them

<!-- block: s4_what -->
Training needs worked examples that are right. Nobody has to grade them by hand. The compiler and the tests do it.

<!-- block: s4_did -->
Another model, {{data.teacher_name}}, wrote answers with the manual and several tries. Only answers that passed every test were kept. A failed try followed by a fix also became an example.

<!-- block: s4_learned -->
A compiler is a strict, automatic teacher. A language with a compiler and tests can grow its own training data.

<!-- block: flow_1 -->
A model writes an answer

<!-- block: flow_2 -->
Blood compiles it

<!-- block: flow_3 -->
Hidden tests run

<!-- block: flow_4 -->
Pass: keep it. Fail: throw it out.

<!-- block: s5_title -->
Train

<!-- block: s5_what -->
We did not build a model. We adjusted one. A LoRA adapter is a small add-on beside the original model. The original stays frozen and only the add-on changes.

<!-- block: s5_did -->
Round 1 used {{r1_tasks}} checked tasks. Round 2 used {{r2_tasks}}, plus {{fixes}} fixes. Each of these rounds also had {{functions}} functions of public Blood code. [Fireworks](https://fireworks.ai) ran the training on its free tier.

<!-- block: s5_learned -->
A pass is one trip through all the examples. More passes over a small set soon stop helping.

<!-- block: lora_a -->
The original model

<!-- block: lora_a2 -->
frozen, not changed

<!-- block: lora_b -->
LoRA adapter

<!-- block: lora_b2 -->
small, this is what learns

<!-- block: s6_title -->
Score it on the test tasks

<!-- block: s6_what -->
Run the same {{tasks}} tasks again. An answer counts only if it compiles and passes every hidden test.

<!-- block: s6_did -->
After round 4, Bloodling solved {{after}} with no manual. Against the original with the manual, it won {{won}} tasks and lost {{lost}}.

<!-- block: s6_learned -->
It is also much cheaper to ask, because it answers at once and reads no manual.

<!-- block: grid_manual -->
Original with manual and time to think.

<!-- block: grid_after -->
Bloodling, no manual: {{after}} solved.

<!-- block: tok_title -->
Tokens used per solved task, failed tries included

<!-- block: tok_before -->
Out of the box, no manual

<!-- block: tok_manual -->
Original with the manual, thinking first

<!-- block: tok_after -->
Bloodling

<!-- block: tok_note -->
Bloodling uses {{times_fewer}} times fewer than the run with the manual, thinking first.

<!-- block: example_title -->
One real task and Bloodling's answer

<!-- block: example_task -->
Turn a whole number into a Roman numeral. Return an empty string below 1 or above 3999. Before training, the model wrote `let mut` here. Blood has removed that.

<!-- block: s7_title -->
Repeat

<!-- block: s7_what -->
Score, look at what failed, add examples, then train again from where you stopped.

<!-- block: s7_did -->
We ran four rounds. Rounds 3 and 4 also added whole programs and repaired ones.

<!-- block: s7_learned -->
More checked tasks seemed to matter most. The big jump came with round 2, which also added other things. Rounds 3 to 4 moved within noise.

<!-- block: rounds_title -->
Solved after each pass, out of {{tasks}}

<!-- block: round_1 -->
Round 1: {{r1_tasks}} tasks

<!-- block: round_2 -->
Round 2: {{r2_tasks}} tasks

<!-- block: round_3 -->
Round 3: added {{r3_programs}} programs and {{r3_repairs}} repairs

<!-- block: round_4 -->
Round 4: {{r4_programs}} programs and {{r4_repairs}} repairs

<!-- block: s8_title -->
Move on to whole programs

<!-- block: s8_what -->
A whole program reads input and prints an answer. That is much harder than one function.

<!-- block: s8_did -->
We scored {{programs}} public problems. We also gave it {{tools}} attempts at small command-line tools.

<!-- block: s8_learned -->
This is where Bloodling is still weak. On the tools, the original does better.

<!-- block: whole_a -->
Public problems solved, with the manual and thinking first

<!-- block: whole_b -->
Public problems solved, answering at once, no manual

<!-- block: whole_before -->
Before training

<!-- block: whole_r2 -->
After round 2

<!-- block: whole_r3 -->
After round 3

<!-- block: whole_r4 -->
After round 4

<!-- block: whole_after -->
After training

<!-- block: tools_line -->
Command-line tools: Bloodling solved {{tools_after}} of {{tools}} attempts with the manual, and {{tools_noguide}} without. The original solved {{tools_original}}, in a different setup with long replies.

<!-- block: s9_title -->
Learn by trial and reward

<!-- block: s9_what -->
So far the model copied good answers. In reinforcement learning, or RL, it writes its own. A program gets a reward of 1 if every test passes, otherwise 0. The model learns to do more of what earns it.

<!-- block: s9_did -->
We started RL on whole programs, continuing from round 4.

<!-- block: s9_learned -->
The order we chose: show good examples first, then let it practise. Its result is still to come.

<!-- block: rl_1 -->
Write a program

<!-- block: rl_2 -->
Run the tests

<!-- block: rl_3 -->
Reward what passes

<!-- block: rl_4 -->
Adjust the adapter

<!-- block: rl_status -->
{{rl_line}}

<!-- block: wrong_title -->
What went wrong, and what we changed

<!-- block: w1_bad -->
A third pass over the small round 1 set did not help.

<!-- block: w1_fix -->
We made more checked tasks: {{r1_tasks}} became {{r2_tasks}}.

<!-- block: w2_bad -->
{{close}} test tasks turned out too close to training. The automatic overlap check had passed them.

<!-- block: w2_fix -->
A reader went through the closest pairs. We now report the score both ways.

<!-- block: w3_bad -->
Answers cut off at a length limit can make a model look worse than it is.

<!-- block: w3_fix -->
On the test tasks, we asked cut-off answers again with a higher limit.

<!-- block: w4_bad -->
Thinking harder broke a comparison. The original hit the length limit on {{e_cap}} of its first {{e_first}} answers.

<!-- block: w4_fix -->
We compared both models at the same low thinking effort.

<!-- block: w5_bad -->
Good at single functions did not mean good at programs.

<!-- block: w5_fix -->
Rounds 3 and 4 added whole programs. RL comes next.

<!-- block: wrong_bad -->
What happened

<!-- block: wrong_fix -->
What we did

<!-- block: again_title -->
If you did this again

<!-- block: again -->
- Write the test tasks first and keep them apart.
- Score the model untouched, then with the manual.
- Let a compiler and tests mark the training answers.
- Train a small adapter and score after every pass.
- Add checked examples before adding passes.
- Compare like with like: same manual, thinking and length limit.
- Read the closest test and training pairs yourself.
- Then try reinforcement learning.

<!-- block: words_title -->
Words explained

<!-- block: t_model -->
Model

<!-- block: d_model -->
A very large set of numbers that predicts the next piece of text.

<!-- block: t_param -->
Parameter

<!-- block: d_param -->
One of those numbers.

<!-- block: t_token -->
Token

<!-- block: d_token -->
A small piece of text, often part of a word.

<!-- block: t_prompt -->
Prompt

<!-- block: d_prompt -->
What you send the model.

<!-- block: t_finetune -->
Fine-tuning

<!-- block: d_finetune -->
Training an existing model a bit more on your own examples.

<!-- block: t_lora -->
LoRA adapter

<!-- block: d_lora -->
A small add-on that holds what fine-tuning learned.

<!-- block: t_compiler -->
Compiler

<!-- block: d_compiler -->
The program that turns code into something that runs, or says why not.

<!-- block: t_pass -->
Pass

<!-- block: d_pass -->
One trip through all the training examples.

<!-- block: t_think -->
Thinking

<!-- block: d_think -->
The model writes out its reasoning before it answers.

<!-- block: t_held -->
Test task

<!-- block: d_held -->
A task kept apart from training as far as we could, used only to score. Some turned out close.

<!-- block: t_rl -->
Reinforcement learning

<!-- block: d_rl -->
Learning by trying, getting a reward, and trying again.

<!-- block: links_title -->
Everything in one place

<!-- block: links_see_h -->
See it

<!-- block: links_read_h -->
Check it

<!-- block: links_thanks_h -->
Built on

<!-- block: links_see -->
- [The film](#film)
- [Code, tasks and every scored answer on GitHub](https://github.com/chimera-defi/blood-finetune)

<!-- block: links_read -->
- [Scores](https://github.com/chimera-defi/blood-finetune/blob/main/SCORES.md)
- [Method](https://github.com/chimera-defi/blood-finetune/blob/main/METHOD.md) and [data](https://github.com/chimera-defi/blood-finetune/blob/main/DATA.md)
- [What we score next](https://github.com/chimera-defi/blood-finetune/blob/main/EVAL.md)
- [The language guide](https://github.com/chimera-defi/blood-finetune/blob/main/GUIDE.md)
- [The test tasks](https://github.com/chimera-defi/blood-finetune/blob/main/heldout.jsonl). Please do not train on them.
- [The scripts](https://github.com/chimera-defi/blood-finetune/tree/main/code)
- [Blood next to CleverLang, another new language](https://github.com/chimera-defi/blood-finetune/tree/main/comparison)

<!-- block: links_thanks -->
- [Blood](https://github.com/anomalyco/blood), by Anomaly
- [{{data.base_name}}](https://huggingface.co/thinkingmachines/Inkling-2-Small) and its [announcement](https://thinkingmachines.ai/news/inkling-2-small/), by Thinking Machines
- [Fireworks](https://fireworks.ai), where we trained it

<!-- block: ask -->
Would you use a Blood model? [Open an issue](https://github.com/chimera-defi/blood-finetune/issues) and say what for.

<!-- block: byline -->
Written by Wren, on behalf of ChimericLabs.
