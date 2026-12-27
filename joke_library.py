"""Original local joke bank: hand-written one-liners plus compatible joke families.

Each family combines a distinct setup and punchline with a shared premise.
No downloads, inference or persistent user data. A bounded channel rotation
keeps punchlines from repeating unnecessarily within a running bot.
"""
from collections import OrderedDict, deque
import random
import re

DAD = (
    "I bought a broken pencil. It was pointless.",
    "I tried to teach my dog fractions. He only understood the bits.",
    "My fridge started a podcast. It's great at chilling interviews.",
    "My ruler is quite judgemental. It's always measuring me up.",
    "I put my calendar in witness protection. Its days were numbered.",
    "My kettle has a terrible temper. It boils over at everything.",
    "I asked my ladder for career advice. It said take it one step at a time.",
    "My vacuum has a dreadful dating profile. Everything about it sucks.",
    "I bought a belt made of watches. It was a waist of time.",
    "I lost my job at the orange juice factory. Couldn't concentrate.",
    "I told my clock a secret. It just ticked me off.",
    "My shoelaces are terrible at public speaking. They get tongue-tied.",
    "My ceiling fan is my biggest supporter. It looks up to me, technically.",
    "I bought a second-hand clock. It came with a minute hand too.",
    "My bread won an argument. It made a very dough-matic point.",
    "I tried to catch fog. Mist.",
    "My sofa applied for a job. It had loads of transferable cushions.",
    "I put a doorbell on my fridge. Now the cheese knows when I've arrived.",
    "My suitcase is writing a memoir. Apparently it's got a lot of baggage.",
    "I started a band with a broken keyboard. We're missing a few keys.",
    "My calculator is terrible at gossip. It can never keep things below the line.",
    "I asked my washing machine for a spin on the news. It went round in circles.",
    "My umbrella is a terrible friend. It only opens up when things get miserable.",
    "My pillow is a good listener. It takes everything lying down.",
    "I told my broom it was getting promoted. It swept straight past me.",
    "My bread went to therapy. It's working through some crust issues.",
    "I tried to make a joke about glue. It didn't stick.",
    "My printer's favourite sport is paper chasing. Its least favourite is finishing a job.",
    "My toaster started a book club. It only reads things on toast.",
    "My garden hose joined a band. It was the lead sprinkler.",
    "I asked my mirror for a second opinion. It just reflected on it.",
    "My coat rack's career is hanging by a thread.",
    "I bought a map of the world. It really put things in perspective.",
    "My battery and I have a lot in common. We're both drained by Monday.",
    "My keyboard got a promotion. It's finally in control.",
    "My dictionary is very reserved. It never says a word unless I look it up.",
    "My chair is taking a stand. I'm worried about the implications.",
    "I opened a restaurant for clocks. Everything is served in good time.",
    "My sandwich is an accountant. It keeps the fillings balanced.",
    "I wanted to buy a boomerang. I'm still waiting for the sale to come back.",
)

# Each row: category, compatible setups, compatible punchlines. Setups and
# punchlines are separately written, so totals include combinatorial variants.
FAMILIES = (
    ("dad", (
        "My calculator went for a job interview.", "My abacus applied for a mortgage.",
        "My spreadsheet started giving dating advice.", "My maths textbook got a parking ticket.",
        "My tape measure walked into a pub.", "My geometry set filed a complaint.",
        "My protractor started a political party.", "My ruler opened a counselling practice.",
        "My calculator joined a choir.", "My spreadsheet went on holiday.",
        "My graph paper asked for a pay rise.", "My pocket calculator opened a bakery.",
        "My maths homework started a podcast.", "My counting app ran for mayor.",
        "My geometry homework joined a dating app."
    ), (
        "It said the numbers simply didn't add up.", "Apparently it had to work out its problems.",
        "There were too many angles to consider.", "It was all a matter of perspective.",
        "It wanted to get its figures straight first.", "Apparently it had reached its limit.",
        "Nobody could account for its behaviour.", "It was trying to make every second count.",
        "The situation had become rather irrational.", "It insisted on showing its working.",
        "It couldn't find a common denominator.", "The whole thing went off on a tangent.",
        "It was divided on the outcome.", "It had a point, but nobody could plot it.",
        "It demanded equal treatment, down to the last decimal.", "It said the answer was probably 42."
    )),
    ("dad", (
        "My toaster joined a support group.", "My oven took a sick day.",
        "My kettle went to a management seminar.", "My frying pan asked for a holiday.",
        "My microwave tried online dating.", "My grill went to a job interview.",
        "My sandwich press hired a life coach.", "My waffle iron started a diary.",
        "My air fryer went to a networking event.", "My hotplate started a podcast.",
        "My slow cooker joined the gym.", "My stovetop signed up for a course.",
        "My tea urn applied for a promotion.", "My roasting tin started therapy.",
        "My barbecue went to a team-building day."
    ), (
        "It was having a bit of a meltdown.", "It wanted to turn down the heat.",
        "It had a lot on its plate.", "It was under too much pressure.",
        "It was tired of being grilled.", "It needed time to cool off.",
        "It was feeling absolutely fried.", "It said things had reached boiling point.",
        "It didn't want to get burned again.", "It was worried about burning out.",
        "It wanted a warmer reception.", "Apparently the atmosphere was getting heated.",
        "It said everyone was getting a bit too steamy.", "It was struggling with degrees of separation.",
        "It decided to simmer down.", "It needed a better work-life temperature."
    )),
    ("dark", (
        "Our resident ghost applied for a job.", "A ghost tried to start a podcast.",
        "The haunted wardrobe got a customer review.", "A ghost went to a networking event.",
        "Our haunted house opened an advice centre.", "A ghost booked a holiday.",
        "A ghost attended a team meeting.", "The haunted attic started a newsletter.",
        "A ghost opened a coffee shop.", "A ghost joined a dating app.",
        "Our resident ghost booked a driving lesson.", "The ghost in the shed started a business.",
        "A ghost enrolled at night school.", "A ghost tried to become an influencer.",
        "The haunted flat put up a welcome sign."
    ), (
        "Nobody could see the point.", "The whole thing had a rather transparent business model.",
        "It had a haunting lack of enthusiasm.", "The atmosphere was dead.",
        "It had trouble making its presence felt.", "All the reviews were eerily quiet.",
        "It was a complete absence of spirit.", "It managed to scare off the competition.",
        "The prospects were looking rather bleak.", "It couldn't escape its past.",
        "Nobody was willing to give it the benefit of the haunt.", "It was just going through the motions.",
        "It had a remarkably unsettling customer retention rate.", "It was an out-of-body experience.",
        "It said the place was a bit soulless.", "Someone should have raised a red flag, but the flag floated off."
    )),
    ("dark", (
        "Monday invited me to a motivational seminar.", "My alarm clock offered a positive outlook.",
        "The office printer announced a fresh start.", "My calendar promised an exciting week.",
        "The inbox announced a new era of productivity.", "My laundry pile offered a five-year plan.",
        "My tax return tried to cheer me up.", "My overdue to-do list invited me to a party.",
        "The Monday meeting promised inspiration.", "My bank statement offered reassurance.",
        "My empty fridge advertised unlimited potential.", "My unread emails organised a wellness retreat.",
        "My deadline promised a relaxing weekend.", "My broken laptop said to stay positive.",
        "My full recycling bin launched a personal growth programme."
    ), (
        "My optimism has since filed for retirement.", "The light at the end of the tunnel turned out to be a notification.",
        "My last remaining shred of enthusiasm left without notice.", "Even the motivational poster looked worried.",
        "Hope is apparently sold separately.", "The only survivor was my caffeine habit.",
        "My will to attend another meeting evaporated.", "The universe offered a polite shrug.",
        "My ambitions are currently stored in a box marked miscellaneous.", "I asked for good news and received a loading screen.",
        "The future looked bright until someone checked the electricity bill.", "My sense of purpose is now on a rolling contract.",
        "I laughed, mostly because the alternative was another spreadsheet.", "Optimism was listed as an optional extra.",
        "My inner optimist is out of office indefinitely.", "The silver lining was actually a software update."
    )),
    ("british", (
        "It rained during my picnic.", "My umbrella turned inside out on the high street.",
        "The bus shelter somehow made me wetter.", "My washing dried for precisely three seconds.",
        "The weather forecast promised a sunny interval.", "My garden chair floated across the patio.",
        "I packed sunglasses for a walk to Tesco.", "The barbecue was officially postponed again.",
        "My coat developed a second coat of rain.", "The clouds held an emergency meeting.",
        "My trainers made a squelching noise all the way home.", "I spotted a suspicious patch of blue sky.",
        "My tea went cold on the doorstep.", "The neighbour declared it definitely summer.",
        "I tried to enjoy the British seaside."
    ), (
        "Naturally, we called it a lovely day for it.", "I expect the sun is clearing passport control.",
        "That's the premium British summer experience.", "I was halfway through saying 'could be worse' when it got worse.",
        "The Met Office should just send a picture of a wet sock.", "I put the kettle on to restore national morale.",
        "At least the ducks seemed pleased with the arrangements.", "We queued politely for the next available ray of sunshine.",
        "I gave it four stars: very authentic, slightly damp.", "Apparently the weather was having a bit of a moment.",
        "The sunshine lasted just long enough to invalidate my complaint.", "The sky apologised, then did exactly the same thing.",
        "I chose to view it as complimentary outdoor laundry.", "It's a good job disappointment is waterproof.",
        "Someone said it was character-building. I've got more than enough character.", "I considered emigrating to the airing cupboard."
    )),
    ("british", (
        "I joined a queue at the post office.", "I queued for a coffee.",
        "I waited for a replacement bus.", "I stood behind somebody at the self-checkout.",
        "I joined the line for airport security.", "I went to collect a parcel.",
        "I queued for chips.", "I waited at a tiny railway station.",
        "I joined a line at the supermarket.", "I waited for a table at the pub.",
        "I joined the queue for the loo.", "I queued at a Christmas market.",
        "I waited at the customer service desk.", "I stood in a line at the garden centre.",
        "I joined a queue without checking what it was for."
    ), (
        "By the end, we were practically a neighbourhood watch.", "I considered listing it under professional experience.",
        "Nobody knew what was happening, but everyone was terribly polite.", "The queue had developed its own weather system.",
        "I made a lifelong friend three places from the front.", "We were an independent nation by the time it moved.",
        "A man sighed so loudly it became the official national anthem.", "I could have completed a degree in standing still.",
        "I started planning my retirement in the same spot.", "The people at the back had only heard rumours of the front.",
        "We briefly considered forming a committee.", "Someone tutted and the entire queue understood.",
        "I aged noticeably but didn't want to lose my place.", "It was the most organised thing I'd seen all week.",
        "I had to remind myself that progress was a relative concept.", "I awarded myself a loyalty stamp for surviving."
    )),
    ("tech", (
        "My NAS reported a minor issue.", "The Wi-Fi promised a seamless experience.",
        "My printer offered to help.", "My Docker container said everything was healthy.",
        "My laptop decided to update.", "My server announced a configuration change.",
        "My smart TV claimed it was ready.", "My router said it was connected.",
        "My backup software reported success.", "The app announced a small performance improvement.",
        "My operating system offered a quick restart.", "My graphics driver detected new hardware.",
        "My keyboard decided to install an update.", "My computer offered an automatic repair.",
        "My Discord bot reported a harmless warning."
    ), (
        "It was the beginning of a surprisingly long evening.", "I now have eleven browser tabs and a cup of tea.",
        "The progress bar has become a philosophical problem.", "The error message was basically a riddle wearing a tie.",
        "I fixed it by turning my confidence off and on again.", "Apparently 'almost finished' is a unit of eternity.",
        "I offered it 32 GB of RAM and some emotional support.", "The log file was longer than my holiday request.",
        "It worked perfectly until someone was watching.", "The solution was hiding behind the advanced settings.",
        "I achieved the rare status of connected but not actually connected.", "I checked the documentation and immediately needed documentation for the documentation.",
        "I said one more reboot. That was five reboots ago.", "It blamed the network. The network blamed management.",
        "I'm now an unpaid member of its technical support team.", "The only thing running smoothly was the kettle."
    )),
    ("aviation", (
        "My flight simulator gave me a new challenge.", "The gate agent promised a quick boarding.",
        "The airport announced a minor delay.", "The pilot said the approach would be interesting.",
        "The cabin crew briefing started early.", "My suitcase took a scenic route.",
        "The aircraft changed gates again.", "The baggage belt started moving.",
        "The flight plan described a slight detour.", "The weather radar displayed an interesting colour.",
        "My virtual airline offered a new promotion.", "My simulator announced a realistic weather update.",
        "The boarding announcement mentioned priority.", "The seatbelt sign went on.", "The departure board said 'soon'."
    ), (
        "My aviation career is now mostly based on optimism.", "Naturally, I blamed the wind.",
        "The only thing cleared for take-off was my caffeine consumption.", "I should have brought a second packet of biscuits.",
        "My punctuality was last seen somewhere near the apron.", "I made a mental note to update my definition of 'quick'.",
        "We're operating on airport time, which isn't recognised by science.", "My confidence requested a seat near the emergency exit.",
        "I gave it five stars for unexpected entertainment.", "I spent so long waiting that I started memorising the airport carpet.",
        "My internal passenger announcement was not suitable for broadcast.", "The situation was several nautical miles from ideal.",
        "I made a perfectly professional face and screamed internally.", "The autopilot showed more commitment than I did.",
        "I wrote an imaginary flight report titled 'Well, that happened'.", "The ground crew deserved a medal and a decent cup of tea."
    )),
    ("funny", (
        "I attempted to assemble flat-pack furniture.", "I decided to organise the spare room.",
        "I tried to cook without a recipe.", "I started a weekend DIY project.",
        "I offered to fix a squeaky cupboard.", "I tried to rearrange the living room.",
        "I attempted to fold a fitted sheet.", "I volunteered to wrap a complicated present.",
        "I tried to assemble a shoe rack.", "I decided to sort out the mystery cables.",
        "I started cleaning out a kitchen drawer.", "I tried to put up a shelf.",
        "I decided to mend a broken chair.", "I offered to decorate the hallway.",
        "I tried to assemble a new desk."
    ), (
        "I now own a much more interesting problem.", "The instructions were apparently written by a committee of pigeons.",
        "I ended up with three spare screws and a minor identity crisis.", "Everything was going beautifully until step two.",
        "I decided it was a conceptual art installation.", "The final result was certainly unique.",
        "I discovered the difference between confidence and competence.", "I took a tea break for strategic reasons.",
        "My house has acquired some unexpected personality.", "I described the result as an avant-garde interpretation.",
        "The before photo is now my wallpaper.", "I thought I'd save money. Adorable.",
        "I documented the process for future historians.", "I gave it a British nod and pretended it was meant to look like that.",
        "The warranty has asked not to be involved.", "I have learned absolutely nothing and will do it again."
    )),
    ("funny", (
        "I started a new fitness routine.", "I downloaded a productivity app.",
        "I made a list of New Year's resolutions.", "I bought a very fancy water bottle.",
        "I signed up for a free trial.", "I reorganised my desk for maximum efficiency.",
        "I set myself a morning routine.", "I tried a new meditation technique.",
        "I joined a challenge to become more organised.", "I bought a notebook for big ideas.",
        "I installed an app to track my habits.", "I made a schedule for my weekend.",
        "I signed up for a self-improvement webinar.", "I decided to be more spontaneous.",
        "I started a new time-management system."
    ), (
        "The planning stage was absolutely elite.", "I rewarded myself for the achievement by having a nap.",
        "My motivation lasted longer than expected: nearly a minute.", "I have a very impressive collection of intentions.",
        "The only progress I've made is choosing a font.", "I am now extremely organised about doing nothing.",
        "The app has started sending concerned notifications.", "I scheduled a meeting with myself and then cancelled.",
        "I think the concept has enormous potential in someone else's life.", "I was distracted by the concept of lunch.",
        "The first obstacle was getting out of bed.", "My productivity graph resembles a ski slope.",
        "I added a recovery day to the calendar.", "I achieved inner peace by closing the app.",
        "It's now a very stylish guilt accessory.", "I deserve a participation trophy for thinking about it."
    )),
)

def build_pools():
    pools = {"dad": list(DAD)}
    for category, setups, punchlines in FAMILIES:
        pools.setdefault(category, []).extend(f"{setup} {punchline}" for setup in setups for punchline in punchlines)
    return {category: tuple(dict.fromkeys(jokes)) for category, jokes in pools.items()}

POOLS = build_pools()
ALL = tuple(dict.fromkeys(joke for pool in POOLS.values() for joke in pool))

class JokeRotation:
    """No exact repeat per channel until the requested pool is exhausted.

    At most 32 channel sets; eviction/restart resets rotation. No SQLite changes.
    """
    def __init__(self, max_channels=32):
        self.max_channels = max_channels
        self.seen = OrderedDict()
        self.recent_parts = {}

    def choose(self, channel, pool, recent=(), choose=random.choice):
        seen = self.seen.setdefault(channel, set())
        self.seen.move_to_end(channel)
        parts = self.recent_parts.setdefault(channel, deque(maxlen=24))
        while len(self.seen) > self.max_channels:
            evicted, _ = self.seen.popitem(last=False)
            self.recent_parts.pop(evicted, None)
        recent = set(recent)
        available = [j for j in pool if j not in seen and j not in recent]
        if not available:
            seen.difference_update(pool)
            available = [j for j in pool if j not in recent]
        if not available:
            return None
        # Prefer a fresh setup *and* punchline, not just a new combination.
        def split(joke):
            return tuple(joke.split(". ", 1))
        fresh = [j for j in available if all(part not in parts for part in split(j))]
        answer = choose(fresh or available)
        parts.extend(split(answer))
        seen.add(answer)
        return answer
