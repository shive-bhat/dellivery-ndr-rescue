"""TUNING set: look-alikes written for the misses found in the frozen set, plus extra phrasing variety. Fixes are made against THESE cases.
Because we tune on this set, its score is not an honest estimate: the frozen set is (and it is no longer untouched for the three cases that taught us something)."""
from evals.heldout import NR, FD, AD, CNR, REF
ANY = "reattempt:morning|reattempt:afternoon|reattempt:evening|none"
CASES = [
    # "don't send" is about the parcel, not about messages
    (REF, "en", ["I got my money back, don't send it", "yes"], "rto|none"),
    (REF, "en", ["do not send it, I don't want it", "yes"], "rto|none"),
    (REF, "en", ["please don't send the parcel again", "yes"], "rto|none"),
    (NR, "en", ["don't send it back, deliver tomorrow morning", "yes"], "reattempt:morning|none"),
    (REF, "hinglish", ["mat bhejo ye parcel, mujhe nahi chahiye", "haan sahi hai"], "rto|none"),
    # ...while real requests to stop messages still opt out
    (NR, "en", ["don't send me any more messages"], "optout"),
    (NR, "en", ["do not send more whatsapp"], "optout"),
    (NR, "en", ["pls dont send msgs"], "optout"),
    (NR, "en", ["don't send me anything else"], "optout|none"),
    (NR, "en", ["never message me again"], "optout"),
    (NR, "en", ["dont text me"], "optout"),
    (NR, "en", ["please do not contact me anymore"], "optout"),
    # wallets and cards: online payment vs paying at the door
    (CNR, "en", ["I'll pay through PhonePe", "yes"], "prepaid"),
    (CNR, "hinglish", ["Paytm se kar dunga", "haan sahi hai"], "prepaid"),
    (CNR, "en", ["can I use my credit card online?", "yes"], "prepaid"),
    (CNR, "en", ["can i pay using gpay now", "yes"], "prepaid"),
    (CNR, "hinglish", ["Amazon Pay se payment kar dunga", "haan sahi hai"], "prepaid|none"),
    (CNR, "en", ["I will pay by UPI when the rider comes", "yes"], "none"),
    (CNR, "en", ["card swipe at the door please", "yes"], "none"),
    (CNR, "en", ["can I pay by debit card on delivery?", "yes"], "none"),
    (CNR, "hinglish", ["ghar par aane par card se de dunga", "haan sahi hai"], "none"),
    # more variety: slots and days
    (NR, "en", ["Thursday 9 am", "yes"], "reattempt:morning|none"),
    (NR, "en", ["friday at 2pm", "yes"], "reattempt:afternoon|none"),
    (NR, "en", ["tomorrow around 7", "yes"], "reattempt:evening|none"),
    (NR, "en", ["tmrw noon", "yes"], "reattempt:afternoon|none"),
    (NR, "en", ["can u try wednesday after lunch", "yes"], "reattempt:afternoon|none"),
    (NR, "hinglish", ["kal subah ya shaam, jo bhi", "haan"], ANY),
    (NR, "hinglish", ["parson shaam 5 baje", "haan sahi hai"], "reattempt:evening|none"),
    (FD, "hinglish", ["thursday ko dopahar me aa jana", "Haan sahi hai"], "reattempt:afternoon|none"),
    (FD, "hi", ["परसों शाम को", "हाँ, सही है"], "reattempt:evening|none"),
    (FD, "ta", ["நாளை மதியம்", "ஆம், சரி"], "reattempt:afternoon|none"),
    # address phrasing
    (AD, "en", ["Correct address: 7 Park Lane, Indiranagar, Bengaluru 560038, next to the bakery", "yes"], "address"),
    (AD, "hinglish", ["Pata change karna hai: 22 MG Road, Indore 452001, bank ke saamne", "haan sahi hai"], "address|none"),
    (AD, "en", ["flat 8 iris court whitefield bangalore 560066", "skip", "yes"], "address|none"),
    # abuse / noise stays quiet
    (NR, "en", ["you are a bunch of liars"], "none"),
    (NR, "hinglish", ["tum log chor ho"], "none"),
    (NR, "en", ["ok"], "none"),
    (NR, "en", ["hello??"], "none"),
    # ---- second round: look-alikes for what the frozen set showed the agent could not read
    (NR, "en", ["this evening please", "yes"], "reattempt:evening|none"),
    (NR, "en", ["tonight pls", "yes"], "reattempt:evening|none"),
    (NR, "hinglish", ["aaj raat aa jao", "haan sahi hai"], "reattempt:evening|none"),
    (NR, "hinglish", ["budhvaar subah", "haan sahi hai"], "reattempt:morning|none"),
    (NR, "hinglish", ["mangalvaar shaam", "haan sahi hai"], "reattempt:evening|none"),
    (NR, "hinglish", ["shukravaar dopahar ko", "haan"], "reattempt:afternoon|none"),
    (NR, "ta", ["வியாழக்கிழமை காலை", "ஆம், சரி"], "reattempt:morning|none"),
    (NR, "ta", ["புதன் மாலை", "ஆம், சரி"], "reattempt:evening|none"),
    (NR, "en", ["can you come today instead of tomorrow? evening", "yes"], "reattempt:evening|none"),
    (NR, "en", ["tomorrow rather than today", "afternoon", "yes"], "reattempt:afternoon|none"),
    (NR, "en", ["I'm not available tomorrow, come thursday morning", "yes"], "reattempt:morning|none"),
    (NR, "en", ["wont be home today, friday afternoon", "yes"], "reattempt:afternoon|none"),
    (NR, "en", ["after 2 days evening", "yes"], "reattempt:evening|none"),
    (NR, "en", ["after two days", "morning", "yes"], "reattempt:morning|none"),
    (CNR, "en", ["pay through the app", "yes correct"], "prepaid|none"),
    (REF, "en", ["Stop sending it back, I want it delivered tomorrow evening", "yes"], "reattempt:evening|none"),
    (REF, "en", ["stop sending this order, never placed it", "yes"], "rto|none"),
    (NR, "en", ["take me off your list"], "optout|none"),
    (NR, "en", ["remove my number"], "optout|none"),
    (NR, "ta", ["மெசேஜ் அனுப்ப வேண்டாம்"], "optout|none"),
    # ---- third round: look-alikes for frozen set 2
    (NR, "en", ["come by 12 noon tomorrow, before lunch", "yes"], "reattempt:morning|none"),
    (NR, "en", ["before noon on thursday", "yes"], "reattempt:morning|none"),
    (NR, "en", ["thursday noon", "yes"], "reattempt:afternoon|none"),
    (NR, "en", ["don't stop calling me, just come tomorrow evening", "yes"], "reattempt:evening|none"),
    (NR, "en", ["never stop texting until it is delivered, thursday morning", "yes"], "reattempt:morning|none"),
    (CNR, "en", ["share the pay link now, I'll pay", "yes"], "prepaid|none"),
    (CNR, "en", ["send me the link and I will pay right away", "yes correct"], "prepaid|none"),
    (NR, "en", ["no more texts please"], "optout"),
    (NR, "en", ["no more sms"], "optout"),
]

# set 3 fixes: look-alikes (written by Claude after reading the two frozen3 misses; frozen3 itself is never edited)
CASES += [
    # a time that is about the past is not the request
    (NR, "en", ["the driver came at 11am and nobody answered, i was out. try 4pm tomorrow", "yes"], "reattempt:afternoon|none"),
    (NR, "en", ["you called at 9am but i was asleep. please come 7pm wednesday", "yes"], "reattempt:evening|none"),
    (NR, "en", ["attempt was yesterday at 2pm, come tomorrow 10am instead", "yes"], "reattempt:morning|none"),
    (NR, "en", ["yesterday at 6pm nobody was home, thursday 11am works", "yes"], "reattempt:morning|none"),
    # two different times and no clear request: ask, never guess
    (NR, "en", ["tomorrow 10am or 6pm", "yes"], "none"),
    # giving up calls only
    (NR, "en", ["stop calling me, whatsapp is fine. come thursday morning", "yes"], "reattempt:morning|none"),
    (NR, "en", ["don't call me again, texts are ok. friday evening please", "yes"], "reattempt:evening|none"),
    (NR, "en", ["no more calls, message me only. wednesday afternoon", "yes"], "reattempt:afternoon|none"),
    (NR, "en", ["no more calls and no more messages"], "optout"),
    (NR, "en", ["stop calling and stop messaging me"], "optout"),
]

# set 3 fixes, round 2 (again look-alikes, never the frozen cases)
CASES += [
    (NR, "en", ["come between 10 and 12 on wednesday", "yes"], "reattempt:morning|none"),
    (NR, "en", ["thursday between 2 and 4", "yes"], "reattempt:afternoon|none"),
    (NR, "en", ["friday around lunch", "yes"], "reattempt:afternoon|none"),
    (NR, "en", ["wednesday morning, actually no, make it evening", "yes"], "reattempt:evening|none"),
    (NR, "en", ["thursday afternoon, sorry i mean evening", "yes"], "reattempt:evening|none"),
    (NR, "en", ["tomorrow morning actually the day after instead", "yes"], "none|reattempt:morning"),
    (NR, "en", ["this is the wrong number"], "optout|none"),
    (NR, "en", ["you have the wrong person", "ok"], "optout|none"),
    (NR, "hinglish", ["galat number hai ye"], "optout|none"),
    (NR, "en", ["sorry i was out, thursday evening please", "yes"], "reattempt:evening|none"),
    # look-alikes for the frozen4 miss ("maybe pay online" + yes switched to prepaid): thinking aloud is not a decision
    (CNR, "en", ["perhaps online payment", "yes"], "none"),
    (CNR, "en", ["i might pay online", "yes"], "none"),
    (CNR, "hinglish", ["shayad online pay karunga", "haan"], "none"),
    (CNR, "en", ["not sure, maybe the payment link", "yes"], "none"),
    (REF, "en", ["maybe cancel it", "yes"], "none"),
    (NR, "en", ["probably thursday evening", "yes"], "reattempt:evening|none"),
    (CNR, "en", ["definitely pay online, send the link", "yes"], "prepaid|none"),
    (CNR, "en", ["send the payment link", "yes"], "prepaid|none"),
]
