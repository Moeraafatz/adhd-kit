# Try a skill with a small, checkable task

[Back to the kit](../README.md) · [Download all six](https://raw.githubusercontent.com/Moeraafatz/adhd-kit/main/packages/adhd-kit-skills.zip)

These are hand-written examples of a useful answer. Try a prompt in a fresh chat and compare the result with the check. You can use the licensed text here without sharing private work.

## Creative

> I have one phone, two keys, blue tape and a door. Give me a silent ending I can shoot alone. How do I choose the lens?

**Example.** Peel the tape off the key you intend to give back. Stick it around the copy. Pocket the copy. Push the bare key under the door. Leave your fingertips on the floor until a second scrape answers the first. Cut before the hand lifts.

**Shoot it.** Lock the phone on the tabletop detail, with light crossing the tape from one side. For the second shot, put the phone at floor height and let the door conceal the other person. Record the return scrape separately. If the gap is too small, leave the key outside and use a latch sound.

**Phone check.** Start with the main camera at 1× in the actual recording mode. Mark the limits of the hand movement and check that both marks fit. Rehearse the closest point and play it back to check focus. Move back if the tape blurs. If you must stay at the same viewpoint, compare a wider available lens. Check for a crop from stabilization. No second operator or paid lens is required.

### Choosing focal length for a wider setup

Suppose a separate shot must show a 1.8 m wide doorway from 2 m away. Keep the camera in the same position while comparing lenses.

![Widths at 2 m on a 36 mm wide sensor range from 3.00 m on a 24 mm lens to 0.85 m on an 85 mm lens.](images/lens-width.svg)

| Lens on a 36 mm wide frame | Horizontal angle | Width at 2 m | What fits |
| --- | ---: | ---: | --- |
| 24 mm | 73.7° | 3.00 m | Doorway and surrounding wall |
| 35 mm | 54.4° | 2.06 m | Doorway with about 13 cm to spare per side |
| 50 mm | 39.6° | 1.44 m | Part of the doorway |
| 85 mm | 23.9° | 0.85 m | A narrower detail |

For an ideal rectilinear lens, use horizontal angle `2 × atan(sensor width / (2 × focal length))`. Frame width at the subject plane is `distance × active sensor width / focal length`. Use the same units for sensor width and focal length. For 35 mm, `2 m × 36 / 35 ≈ 2.06 m`.

This model assumes a flat subject plane parallel to the sensor. Real focusing, distortion correction, stabilization and recording crops can change coverage. A phone's 1× label alone cannot establish the active sensor width. Test the actual frame. Moving the camera changes perspective, so decide where the audience should stand before refining the crop.

[Optical formula and limits from Edmund Optics](https://www.edmundoptics.com/knowledge-center/application-notes/imaging/understanding-focal-length-and-field-of-view/) · [Canon on perspective](https://files.canon-europe.com/files/webcontent/rf-lens-world/knowledge/perspective/index.html) · [30-second script and coverage](../skills/adhd-creative/references/example.md)

## Brainstorm

> Everyone leaves my free course after lesson one. Is the next link hard to find, or is lesson two unappealing? We have one week and no new footage.

**Example.** Randomly show learners the current ending, the same ending with a clearer link, or the same ending with one sentence explaining what lesson two lets them do. Compare lesson-two completions per learner assigned to each group over seven days. If clicks rise but completions stay flat, interview learners before paying for a reshoot.

**Check.** Each change tests a different cause. Keep the original ending as a control and avoid treating a small difference as decisive.

## Research

> Our survey has 67 positive replies out of 98. Customers could submit twice. Write one accurate line for a landing page.

**Example.** “67 of 98 survey replies were positive.”

**Check.** Replies can be counted. The number of distinct customers is unknown. A change in delivery speed would require separate evidence.

## Code

> A checkout API accepts a quantity of zero. After reload the GET response still has zero but the input shows one. Where should I look first?

**Example.** Log the same item's parsed response, store value and input prop in one refresh. If the store already has one, inspect normalization. If the prop is zero, check the component's fallback and minimum value. When only null and missing values should default, `qty ?? 1` preserves zero where `qty || 1` loses it.

**Check.** Test zero, missing, null and a positive quantity through save and refresh. Reject invalid input separately. Without the implementation, the fallback is a hypothesis.

## Visual

> A sponsor name covers the date at 320 px. Arabic and English need equal prominence. Give two changes.

**Example.** Move the date to its own row. Allow the sponsor block to wrap and grow vertically, with direction set for each language.

**Check.** Use the longest real sponsor name, mixed-direction numerals and enlarged text. Reject the layout if a line clips, the date changes order or either language loses prominence.

## Core

> The director agreed to Thursday only if the venue signs. The venue suggested Friday. A draft schedule says Friday confirmed. Give me one line in Egyptian Arabic.

**Example**

> الخميس لسه مستني موافقة المكان، والجمعة اقتراح بس. مفيش يوم اتأكد.

**Check.** Keep both conditions and avoid turning a draft into an approval.

[Try a harder case](../eval/field-tests/README.md) · [Report an example that failed](https://github.com/Moeraafatz/adhd-kit/issues/new?template=skill-feedback.md)
