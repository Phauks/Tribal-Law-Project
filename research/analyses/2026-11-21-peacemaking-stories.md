# Native nations' stories about making peace: a first catalog

**Status:** research notes, written Nov. 21, 2026, for the peacemaking track and the essays. It lists stories, accounts and teachings about resolving disputes and making peace that Native nations, or Native institutions, have published, and says who would have to agree before any of them is reprinted. It is not a finding about any nation's law or practice, and it retells no story: where a story's content is given, it is quoted in the teller's own words. Judgments are labeled project analysis. The search method and its limits are in the session log, [2026-11-21-peacemaking-stories](../sessions/2026/2026-11-21-peacemaking-stories.md). It builds on the program survey in [2026-11-21-peacemaking-programs](2026-11-21-peacemaking-programs.md) and does not repeat it. Since Nov. 27, 2026 the catalog also takes stories about law, justice and governance generally (decision record [0063](../../docs/decisions/0063-widen-stories-to-law-justice-and-governance.md); section 11).

## Contents

1. Ground rules for collecting stories
2. The record format, and how a story is credited
3. The catalog
4. Anthology shortlist and whose permission each needs
5. What the stories say about protocols
6. Leads that are not stories yet
7. Gaps and next steps
8. Second search: more nations
9. Traditional stories
10. Ancestor stories
11. Stories about law, justice and governance

## 1. Ground rules for collecting stories

The lead author is not Native, and the charter keeps ceremonial, restricted or community-held knowledge out unless the community approves in writing.[^charter-5] Archival practice written by Native and non-Native archivists makes the same point about publishing: "Permission to publish must be obtained from the contributors or home organization."[^protocols] So this collection followed five rules (project analysis):

- **The nation's own telling first.** A nation's government, court, cultural office, press or newspaper outranks a Native institution, which outranks a member writing in their own name, which outranks an outside recorder.
- **Quote, never retell.** Each story is cited directly to the page, opinion or book where it was published, and told only in its teller's exact words: short excerpts (50 words or fewer) with a pinpoint, as the lead author asked on Nov. 21, 2026. Where a telling is Tribal law, a court opinion, or from a publisher that asks to be asked first, the exact words are kept in the project's private files and the record carries only the pinpoint and a fingerprint. The whole story is reprinted only with permission.
- **Record a protocol only when a source states it**, and follow it.
- **Leave out what may be sacred** when the page does not say otherwise.
- **Two permissions for a reprint.** Copyright and cultural authority are asked separately, even when one office holds both.

## 2. The record format, and how a story is credited

The lead author asked how stories should be attributed and in what file format. Decision record [0019](../../docs/decisions/0019-story-records.md) (accepted Nov. 21, 2026) answers with one YAML file per story in `content/stories/`, checked against `schemas/story.schema.json`. In short:

- A **story** has a title, the nations, its kind and length, its methods and topics, and **excerpts**: exact passages from a telling, each with a pinpoint, a word count and a SHA-256 fingerprint. The project writes no summary of its own. The validator checks that each public excerpt matches its fingerprint, stays within 50 words unless the telling may be published in full, and comes from a telling whose permitted uses allow quotation.
- Each **telling** cites one source record, or one private contributor filing for a story that reaches the project from a person. It says whose voice it is (`authority`), how the teller is credited (`credit`), what the project may do with it (`permitted_uses`), who may see it (`access`) and who approved sharing it (`cultural_authority`). These shapes are shared with the contributor intake forms, so a told story and a published story are credited the same way.
- **Protocols** record a season, setting, clan or family ownership, ceremony or name that a source says governs the story.
- **Anthology** says whether it could be reprinted and whose permission each part needs.

**Credit line in print (proposal, project analysis).** A reprinted story would carry the nation's own title, the teller as the nation or teller chose, the publisher, and a permission line, with the full Indigo Book citation in the Sources section. Once permission is granted, it might read:

> "Two Row Wampum," as published by the Onondaga Nation. Reprinted with the permission of the Onondaga Nation.

A story cited but not reprinted carries only its citation.

## 3. The catalog

Every record below has access set to "nation review first": none will be published until the nation has seen it (charter, commitment 4).[^charter-4] "Teller's authority" is whose voice the cited telling is. A blank protocol cell means no source read stated one, not that none exists.

| Story record | Nation | Kind and length | Teller's authority | Protocol stated | Anthology candidate |
| --- | --- | --- | --- | --- | --- |
| `onondaga-nation-founding-of-the-great-peace`[^onondaga-history] | Onondaga Nation | historical account, long | nation government | | yes |
| `onondaga-nation-two-row-wampum`[^two-row][^onondaga-timeline] | Onondaga Nation | historical account, short | nation government | | yes |
| `haudenosaunee-wampum-records-agreements`[^onondaga-wampum][^hcf-wampum] | Onondaga Nation; Haudenosaunee Confederacy | teaching, short | nation government | sacred use of wampum | no |
| `oneida-indian-nation-tree-of-peace`[^oneida] | Oneida Indian Nation | teaching, one sentence | nation government | | no |
| `ltbb-reviving-odawa-peacemaking`[^ltbb] | Little Traverse Bay Bands of Odawa Indians | community voices, long | nation court | | yes |
| `kake-guwakaan-deer-people`[^kake] | Organized Village of Kake | teaching in the Tribe's code, a paragraph | nation government | the code calls Guwakaan a sacred clan | no |
| `tlingit-law-and-peace-ceremonies`[^shi-books][^shi-exhibit][^juneau] | Tlingit (regional Tribe's profile used) | historical account, book | Native institution; Tlingit author | ask about clan ownership | yes |
| `navajo-nation-journey-narrative-and-the-courts`[^nn-guide] | Navajo Nation | teaching, a paragraph | nation court | | no |
| `navajo-peacemaking-paternity-account`[^tcj] | Navajo Nation | program story, short | outside recorder | | no |
| `hopi-clan-land-dispute-ross-v-sulu`[^ross][^hopi-cpo] | Hopi Tribe | court opinion, long | nation court | stories published without permission | no |
| `tohono-oodham-lopez-my-story`[^lopez] | Tohono O'odham Nation | oral history, long | member author | | yes (excerpt) |
| `lakota-wolakota-leaders-mediate`[^rosebud][^wolakota-sr] | Rosebud Sioux Tribe; Standing Rock Sioux Tribe | teaching, short | nation government | | yes |
| `omaha-umonhon-oglala-peace`[^othrp] | Omaha Tribe of Nebraska | historical account, book | Native institution | book has a section on the sacred | yes (excerpt) |
| `southern-ute-peace-with-the-spanish`[^ute] | Southern Ute Indian Tribe | historical account, book | nation government | | no |
| `cherokee-nation-reunification-1839`[^cn-history][^cn-culture] | Cherokee Nation | historical account, a paragraph | nation government | ceremonial life not shared publicly | no |
| `cherokee-tohi-balance`[^motcp] | Eastern Band of Cherokee Indians | teaching, a paragraph | Native institution (relation to the Band not confirmed) | | no |
| `seminole-green-corn-disputes-settled`[^semtribe] | Seminole Tribe of Florida | one published fact | nation | ceremonial; undisclosed places; spring | no |
| `native-hawaiian-hooponopono-family-legacy`[^paglinawan][^nana] | Native Hawaiian community (not a tribe) | oral history, short | Native institution | | yes |
| `round-valley-yurok-treaty-of-friendship`[^rvit] | Round Valley Indian Tribes; Yurok Tribe | present-day agreement, a paragraph | nation government | | yes (the treaty text, if both agree) |
| `coeur-dalene-1858-treaty-of-friendship`[^cda] | Coeur d'Alene Tribe | historical account, a paragraph | nation government | | no |

**What the catalog shows (project analysis).**

- **Peace between nations is what nations publish most.** Six of the twenty records concern peace or agreement between nations, from the Great Peace and the Two Row Wampum to a Treaty of Friendship signed in 2025. Stories about a quarrel between two people are rare on the web; the ones found are in a memoir, a magazine account and a court's community interviews.
- **Courts and codes are a source of stories.** The Kake code opens with the Tribe's own account of where its peacemaking comes from (§ 1.01.010; the words are held privately because the code is Tribal law), and the Navajo Judicial Branch writes that "[t]he history of our judiciary begins in our ancient history."[^kake][^nn-guide] The Hopi Appellate Court's decision shows a court sending a clan dispute back to the village.[^ross]
- **Several nations tell the same lesson about the mediator.** The Lakota Wolakota teaching, which two nations publish, says: "Leaders should always look for a compromise between two irreconcilable forces. Never take sides because a leader should be able to mediate in order to make the best decision for the people."[^rosebud][^wolakota-sr] This is the closest thing in the catalog to a nation's own statement of a mediator's duty. It is one teaching from one people, not a general Native view.

## 4. Anthology shortlist and whose permission each needs

These are candidates only. Nothing has been asked. The record for each holds the details.

| Candidate | Copyright | Cultural authority | Notes |
| --- | --- | --- | --- |
| Two Row Wampum (Onondaga) | Onondaga Nation | Onondaga Nation Council of Chiefs | Short and complete. |
| The founding of the Great Peace (Onondaga) | Onondaga Nation | Onondaga Nation Council of Chiefs | Other Haudenosaunee nations tell it too; ask whether the Nation prefers its text be paired with theirs. |
| Wolakota: Code of Behavior | Rosebud Sioux Tribe; Standing Rock Sioux Tribe | the same | Short; about the mediator's role. |
| Reviving Odawa peacemaking (LTBB) | LTBB Judicial Branch; the quoted paper's author | LTBB Judicial Branch | Community members' voices. |
| Tlingit law and peace ceremonies (Worl 2020) | Sealaska Heritage Institute | Sealaska Heritage Institute, on whether a clan must also agree | Read the booklet first. |
| Umonhon and Oglala peace (OTHRP) | Omaha Tribal Historical Research Project | Omaha Tribe of Nebraska | Excerpt; leave out the section on the sacred. |
| My Story (Danny Lopez) | the author's family or estate; AILDI | Tohono O'odham Nation (office to identify) | Excerpt on settling matters the traditional way. |
| Hoʻopono family legacy | Liliʻuokalani Trust | the teller | Native Hawaiian section, labeled as not a tribe. |
| Treaty of Friendship (Round Valley and Yurok) | both nations | both nations | The treaty text, if both agree. |

Two published anthologies show that a collection like this can be done and how it was framed: *Justice as Healing*, from Living Justice Press, and *Navajo Nation Peacemaking*, from the University of Arizona Press, whose page offers reprint licenses.[^mccaslin][^nielsen-zion] Neither was read beyond the publisher's page, so whether their contributors wrote about their own nations is not yet known.

## 5. What the stories say about protocols

The sources themselves state the rules a collection must follow (project analysis of the statements cited):

- **The Hopi Tribe** says that many Hopi stories told to outsiders were published without the storytellers' permission.[^hopi-cpo] No Hopi story is described here.
- **The Cherokee Nation** says much of the spiritual and ceremonial side of traditional Cherokee life is not shared publicly.[^cn-culture] The **Chickasaw Nation** describes its oral histories as "sacred stories."[^chickasaw] The **Haudenosaunee Confederacy** says wampum had "a more sacred use."[^hcf-wampum]
- **The Seminole Tribe of Florida** publishes that disputes are settled during the Green Corn Dance, held each spring at undisclosed places.[^semtribe] The project records that one fact and nothing about the ceremony.
- **The Organized Village of Kake** calls Guwakaan a sacred clan, and also says no one can own the process of peacemaking.[^kake]
- **Local Contexts** gives communities their own Labels for seasonal, sacred and permission conditions.[^tk-labels] The schema records a Label only when a community applies it (charter, commitment 5).[^charter-5]

No source read stated a seasonal rule for any story in the catalog, so no seasonal protocol was recorded for one. That is a statement about the pages read, not about the stories; asking each nation is the only way to know (project analysis).

## 6. Leads that are not stories yet

Program pages that describe a nation's peacemaking or traditional court but tell no story: the Colville Peacemaker Circle, the Wilton Rancheria Traditional Court, the Ho-Chunk Traditional Court and the Yurok Tribal Court.[^colville][^wilton][^ho-chunk][^yurok] Each is a place to ask for a story the nation chooses to share. Others to follow:

- **Navajo Nation:** the Judicial Branch's "History of Peacemaking" page and the Navajo Supreme Court's *G.M. v. F.A.*, which a blog summary says quotes a teaching about the family and the hogan.[^nn-guide] Both are on the pull list.
- **Anishinaabe law:** Matthew L.M. Fletcher's article uses Anishinaabe stories, some from anthropologists' reports, on how communities answered killings and revenge.[^fletcher] Read before deciding whether it belongs; some stories it discusses may be sensitive.
- **Alaska:** Sealaska Heritage Institute's War and Peace exhibit and the film *Haa Shagoon*;[^juneau] Yup'ik elders' teachings collected with the Calista Elders Council (on the pull list).

## 7. Gaps and next steps

- **Not reached or blocked** (see both session logs): Mohegan, Penobscot, Oneida Nation of Wisconsin, Seneca, Tuscarora, Siletz, Swinomish, Zuni, the Eastern Band's own sites, the Yurok code site, the Sault Ste. Marie Tribe, the Mille Lacs Band, Nambé Pueblo and others. The lead author offered on Nov. 21, 2026 to check blocked pages by hand.
- **Ask, do not search.** The richest stories are likely to come from asking the nations' cultural offices and peacemaking programs, through the contributor intake forms, rather than from the web (project analysis). The second search, which found program pages far more often than stories, supports this.
- **Pulls.** The library copies, Westlaw searches and pages blocked to automated requests are on the lead author's list of documents to get by hand (`research/documents-to-get.md` in the project's working files).

## 8. Second search: more nations

The lead author approved a second search on Nov. 21, 2026, for Haudenosaunee and Wabanaki nations, Anishinaabe nations in Michigan, Minnesota and Wisconsin, Pomo and Oregon coast nations, and the Pueblos. Method and limits are in the session log, [2026-11-21-peacemaking-stories-second-sweep](../sessions/2026/2026-11-21-peacemaking-stories-second-sweep.md). It added seven stories, each quoted in the teller's own words:

| Record | Nation | Kind | Teller's voice | Anthology |
| --- | --- | --- | --- | --- |
| `red-lake-nation-dakota-seek-peace`[^red-lake] | Red Lake Nation | historical account, two sentences | nation government | no |
| `cayuga-nation-great-law-and-canandaigua`[^cayuga] | Cayuga Nation | historical account, short | nation government | no |
| `saint-regis-mohawk-rekindled-fire-1888`[^srmt] | Saint Regis Mohawk Tribe | historical account, a paragraph | nation government | no |
| `ctclusi-peacegiving-court-second-restoration`[^clusi] | Confederated Tribes of Coos, Lower Umpqua and Siuslaw Indians | program story, short | nation newspaper | yes |
| `cow-creek-xaawiisaa-go-between`[^cow-creek] | Cow Creek Band of Umpqua Tribe of Indians | teaching, two sentences | nation government | no |
| `jemez-pecos-welcome-1838`[^jemez-pecos][^jemez-history] | Pueblo of Jemez | historical account, short | nation cultural office | yes (the 1838 section only) |
| `taos-pueblo-abeyta-water-negotiations`[^taos] | Pueblo of Taos | historical account, a paragraph | nation government | no |

**What the second search shows (project analysis).**

- **A court's founding can be its own story.** The Coos, Lower Umpqua and Siuslaw newspaper calls the Peacegiving Court's founding "a second restoration," after federal restoration in 1984, and Judge Don Costello says it "was a joint effort of our Tribe and members of the Coquille Indian Tribe."[^clusi] This is the clearest account found so far of a community telling how it built its own peacemaking forum.
- **Old roles come back under their own names.** Cow Creek writes that in historical accounts its peacemakers "are referenced as ' xaawiisaa ,' or 'go-between.'"[^cow-creek] (Spacing as on the page.)
- **Welcome after consultation.** The Pueblo of Jemez's cultural office writes that "[a]fter a long consultation with the Jemez leaders the P`ǽ kish were welcomed and accepted by their kin."[^jemez-pecos] The same page goes on to ceremonial matters, which the project does not describe.
- **Pueblo sites say little about resolving disputes.** None of the Pueblo pages reached described peacemaking or a traditional dispute process; the courts' pages describe procedure. That is a fact about the pages, not about the Pueblos.

**Leads from the second search.** Program pages with no story: the Little River Band's Peacemaking program (on hold, per the page), the Leech Lake Band's Bamenim Anishinaabeg program, the Klamath Tribes' Peacemaker Court, the Coos, Lower Umpqua and Siuslaw Peacegiving Court page, and the Northern California Intertribal Court. The Ogichidaa Storytellers' education materials on the Healing Circle Run, among Ojibwe nations after the treaty-rights conflicts, need a confirmed publisher before a record is made. The Mi'kmaq Nation's StoryMap journals ask for permission before any use.

## 9. Traditional stories

The lead author asked on Nov. 21, 2026 whether the search had looked for traditional stories, which he called myth and mythology, and not only accounts of real events. The first two searches allowed them but found almost none. A third search looked only for traditional stories that nations themselves publish. Method and limits are in the session log, [2026-11-21-peacemaking-traditional-stories](../sessions/2026/2026-11-21-peacemaking-traditional-stories.md). The project says "traditional stories" rather than "myths," because many Native writers hear "myth" as "untrue" (project analysis; the terminology guide does not yet cover the word).

| Record | Nation | Kind | Teller's voice | Anthology |
| --- | --- | --- | --- | --- |
| `seminole-little-frog`[^semtribe-frog] | Seminole Tribe of Florida | traditional story, a paragraph | nation government (told by Betty Mae Jumper) | yes |
| `oneida-indian-nation-how-the-clans-were-chosen`[^oneida-clans] | Oneida Indian Nation | traditional story, short | nation government | yes |
| `oneida-indian-nation-my-home-turtle-and-beaver`[^oneida-my-home] | Oneida Indian Nation | traditional story (described only) | nation government | not yet assessed |
| `onondaga-nation-founding-of-the-great-peace` (second telling)[^hcf-creation] | Haudenosaunee Confederacy | founding account | the Confederacy | already a candidate |

**What the traditional stories show (project analysis).**

- **A village at an impasse.** The Oneida legend begins with a problem the leaders could not solve: "The leaders of the village were at an impasse." A young man proposes a way through, and the clans that result let one clan "console the grieving clan" while another carries on the village's business.[^oneida-clans] It is the closest thing in the catalog to a traditional story about solving a community problem by changing how people share duties.
- **A quarrel and its consequence.** In Betty Mae Jumper's "Little Frog," a rabbit keeps pestering a frog "until the little frog got really mad and told him, 'I'll fix you up.'"[^semtribe-frog] The story explains a sound in the woods. It is a light story of provocation and consequence, not of reconciliation.
- **Persuasion instead of force.** The Oneida Indian Nation describes "My Home" as a story in which a turtle "finds ways to convince beaver that getting along and caring about the land he lives in is a better way."[^oneida-my-home] The story itself still needs to be read.
- **Deliberation under the tree.** The Haudenosaunee Confederacy's own account says the Peacemaker "told them that all issues concerning the confederacy would be discussed and deliberated under this tree."[^hcf-creation]

**Rules nations state for telling stories.** Three nations say some stories are told only in winter. The Citizen Potawatomi Nation's newspaper says: "There are a number of traditional stories which we are only supposed to share in the wintertime."[^cpn-winter] A Salt River Pima-Maricopa Indian Community article describes "traditional O’odham stories that are told only during the winter months."[^srpmic-winter] The Gila River Indian News writes: "The Creation Stories are traditionally told only when rattlesnakes are hibernating."[^gric-winter] The Seminole Tribe of Florida asks that whoever receives a legend "retell the story as close to the original version as possible,"[^semtribe-frog] which the project follows by quoting, never retelling. None of these rules is stated for a story now in the catalog, but the website should be able to show a story only in its season if a nation asks (the record format already allows it; project analysis).

**Left out on purpose.** The Chickasaw Nation's "The Migration Story" turns on a disagreement that talk could not settle, but the Nation describes its oral histories as sacred stories,[^chickasaw] so it waits for the Nation's guidance. Creation stories on the Seminole and Oneida sites, and a Ponca collection the Tribe calls sacred, were left out for the same reason.

## 10. Ancestor stories

On Nov. 22, 2026 the lead author said what he had most hoped for: traditional stories about the ancestors dealing with disputes. A fourth search looked for them where nations publish such stories: their newspapers and history columns, cultural departments, school lessons and Native-run heritage bodies. For the first time it also read older books by Native authors that are now in the public domain. Method and limits are in the session log, [2026-11-22-peacemaking-ancestor-stories](../sessions/2026/2026-11-22-peacemaking-ancestor-stories.md).

| Record | Nation | Kind | Teller's voice | Anthology |
| --- | --- | --- | --- | --- |
| `lummi-salmon-woman-and-her-children`[^lummi-salmon] | Lummi Nation | traditional story, short | nation cultural office (written by Jewell Praying Wolf James) | yes |
| `lummi-bear-and-the-steelhead`[^lummi-salmon] | Lummi Nation | traditional story, short | nation cultural office (same writer) | yes |
| `yurok-settling-quarrels-by-arbitration`[^thompson] | Yurok Tribe | teaching, two passages | member author (Lucy Thompson, 1916) | yes |
| `dakota-iktomi-and-the-muskrat`[^zitkala] | Yankton Sioux Tribe (Dakota) | traditional story, short | member author (Zitkala-Ša, 1901) | yes |
| `dakota-the-badger-and-the-bear`[^zitkala] | Yankton Sioux Tribe (Dakota) | traditional story, short | member author (Zitkala-Ša, 1901) | yes |
| `ute-mountain-ute-the-sky-people`[^ute-legends] | Ute Mountain Ute Tribe | traditional story, one sentence | nation government | no (ask first) |
| `seneca-race-of-the-turtle-and-the-beaver`[^parker] | Seneca Nation of Indians; Tonawanda Band of Seneca | traditional story, short | author of Seneca descent (Arthur C. Parker, 1923) | no (ask first) |

**What the ancestor stories show (project analysis).**

- **Shared fault and agreed terms.** In the Lummi story of Salmon Woman, the people lose her gift through disrespect, and the story says: "It did not matter whose fault it was, everyone was responsible."[^lummi-salmon] She comes back only on conditions: "His people would have to accept these conditions." And at the end: "The people agreed to the terms and they all became happy once again."[^lummi-salmon] It is the clearest traditional story in the catalog of a broken relationship restored by terms both sides accept.
- **A leader holds his own kin to account.** In the sequel, Bear breaks the village's promise, and "Bear could not deny he was fishing." Raven "had to punish his brother," and then persuades Salmon Woman that "it would be wrong to make all suffer for the poor decision of one."[^lummi-salmon] The story separates the wrongdoer's sanction from the community's shared duty to prevent the next wrong.
- **Arbitrators who are friends to both sides.** Lucy Thompson, a Yurok author, wrote in 1916 that before the White Deerskin Dance "all troubles between individuals, clans and villages are settled, so the whole tribe is in peace." Quarrels were settled "by paying, this was done by arbitration in most of the cases, as they would select the ones that were friends to both sides of the ones in dispute."[^thompson] It is the closest match yet to the model code's arbitration division, and it comes from a Yurok writer, not an outside observer.
- **A broken custom of sharing.** In Zitkala-Ša's Dakota story, Iktomi will not share his food and proposes a race instead: "If I win, I shall not need to share it with you." He loses, and cries, "Oh, if only I had shared my food like a real Dakota, I would not have lost it all!"[^zitkala] The muskrat gives the lesson: "Next time, say to a visiting friend, 'Be seated beside me, my friend. Let me share with you my food.'"
- **Justice as giving back what was taken.** In "The Badger and the Bear," a guest seizes his host's home. The badger pleads, "For the sake of my little ones leave us in peace." Justice comes when the bear is told, "I come to do justice. You have returned only a knife to my poor father. Now return to him his dwelling."[^zitkala] The story treats justice as restoring what was taken, not as punishment (project analysis).
- **Peace among the animals.** The Ute Mountain Ute Tribe's legends page says that when "the animals soon began to fight and kill each other," a ruler was made "to see that they lived in peace."[^ute-legends]
- **A claim settled by a contest.** In the Seneca tale Arthur C. Parker wrote down, Turtle and Beaver both claim the same water. Beaver asks, "Well, what right have you here?" and Turtle answers, "This is my home." Then Turtle asks, "How shall we settle this thing?"[^parker] The Oneida Indian Nation's "My Home" is also a Turtle and Beaver story.[^oneida-my-home]

**Winter stories.** Two more sources state a winter rule. A Karuk Tribe school lesson says: "The Karuk, like most indigenous peoples, traditionally only tell stories when it is cold enough for snow to be in the high mountains. Please respect this tribal code."[^karuk-winter] Parker writes that "the modern Iroquois, following the old time custom, reserves his tales of adventures, myth and fable for winter."[^parker] On Nov. 22, 2026 the lead author decided that the website shows stories with a winter rule year-round, with the rule shown beside them. The Seneca tale is quoted on that basis. The O'odham winter stories noted in section 9 were never collected, so that decision does not yet touch them.

**Leads, not records.**

- **Chickasaw Nation, "How Day and Night Were Divided"** (a THRIVE: Traditions video on Chickasaw.tv): the Nation's description says an animal council approves Squirrel's plan and Bear is angered. It is video only, and like "The Migration Story" it waits for the Nation's guidance on its stories.[^chickasaw]
- **Choctaw Nation, "The Possum and the Wolf"** (Iti Fabvssa column, May 1, 2018): the Nation's translation of a story written down by Henry Halbert in the late 1800s. Deceit answered by death, with no settlement, so a weak fit.
- **Ho-Chunk Nation, Hocak Worak, Jan. 27, 2012, "Old Stories" page:** reprints older newspaper texts, including a legend of a quarrel between water spirits and thunderbirds whose recorder is not named, and Ulysses S. White's "The story of Devils Lake," not yet read.
- **Sisseton Wahpeton Oyate:** Janet Claymore-Ross tells "Iktomi and the Ducks" on Prairie Public's Dakota Datebook (a broadcaster, not the Oyate). Part Two was not read.
- **Squaxin Island Tribe,** "Qawila's the Warrior" (Squaxin Island Museum): allied nations meet in council to decide on a response to raids. It ends in war, not peace.
- **Tanana Chiefs Conference,** "The Story of Tobaan Etseh," from Elder Eliza Jones (Koyukon): animals help Grandma Porcupine cross a river. Cooperation, not a dispute; only the web summary was read.
- **Osage Nation Language Department,** *Coyote and the Bear* (children's book): the newspaper report gives no text.
- **Mi'kmaq,** "Kluskap and the Three Sisters," a teaching sheet from Nova Scotia: a lead for the Canada sidebar, not the main catalog.

**Left out on purpose.** The Cherokee Nation Language Program's "Legend of the Giant Turtles" calls the turtles sacred. Lucy Thompson's story of the people's wandering turns on the Talth's secret lodge. Parker's chapters on medicine societies and the False Faces were not used. A Cherokee Phoenix reprint of a James Mooney text was left out because it is an outside recorder's version.

## 11. Stories about law, justice and governance

On Nov. 27, 2026 the lead author asked that the stories include "stories relating to the law, not just dispute resolution" (decision record 0063). The first search under the wider scope went to books and articles by Native authors published before 1931, because they are in the public domain and can be shown in full (session [2026-11-27-stories-about-law](../sessions/2026/2026-11-27-stories-about-law.md)). Six records were added, each a passage chosen for what it says about law, with any part left out marked where it was. Every full text was compared word by word with a second copy and checked on the page images.

| Record | Nation(s) | What it is about (project analysis) | Linked law |
| --- | --- | --- | --- |
| `mashpee-wampanoag-we-will-rule-ourselves-1833` | Mashpee Wampanoag Tribe | The Mashpee council's resolutions of May 21, 1833 ("we, as a tribe, will rule ourselves, and have the right to do so"), their enforcement on July 1, and the argument with the Governor's councillor over whether the state's laws bound the tribe[^apess] | None on record |
| `nez-perce-joseph-we-never-sold-it` | Nez Perce Tribe; Colville | The laws Chief Joseph's fathers gave the people, and why his band held that the 1855 and 1863 treaties did not sell the Wallowa ("If we ever owned the land we own it still, for we never sold it")[^joseph] | Nez Perce treaties of 1855 and 1863 |
| `sauk-black-hawk-treaty-of-1804` | Sac and Fox Nation; Sac and Fox of the Mississippi in Iowa; Sac and Fox of Missouri | A mission to cover the blood of a killing by payment that came home as a land cession; "whether our nation was properly represented in this treaty?"[^blackhawk] | Treaty with the Sauk and Foxes, 1804 |
| `northern-paiute-the-council-tent-is-our-congress` | Pyramid Lake Paiute Tribe | How Paiute chiefs governed by council, with women and all able to speak ("The council-tent is our Congress"), and how decisions were repeated at every lodge[^hopkins] | None |
| `odawa-blackbird-treaties-of-1836-and-1855` | Little Traverse Bay Bands of Odawa Indians | The 1836 treaty "not with the free will of the Indians," annuities never paid, and the 1855 release clause "never explained to them at the Council of Detroit"[^blackbird] | Treaties of 1836 and 1855 |
| `dakota-zitkala-sa-blue-star-woman` | Yankton Sioux Tribe | A short story about proving membership for an allotment, the lawyers who take half, and a chief jailed for writing to Washington[^bluestar] | Allotment (event) |

Leads not yet followed: Chitto Harjo's testimony at Tulsa on Nov. 23, 1906 (S. Rep. No. 59-5013, pt. 2); the Cherokee memorials to Congress of 1829 and 1830; the Indian-Pioneer Papers; Charles A. Eastman, *From the Deep Woods to Civilization* (1916); and nations' own published histories of their constitutions, courts and treaties, which would be shown under decision record 0036.

[^charter-4]: [Charter, commitment 4](../../docs/charter.md#4-consultation-before-publication).
[^charter-5]: [Charter, commitment 5](../../docs/charter.md#5-cultural-knowledge-and-restricted-material).
[^protocols]: First Archivist Circle, *Protocols for Native American Archival Materials* (2007), [www2.nau.edu](https://www2.nau.edu/libnap-p/protocols.html) (accessed Nov. 21, 2026). Source record: `first-archivist-circle-2007-protocols`.
[^onondaga-history]: *History*, Onondaga Nation, [onondaganation.org](https://www.onondaganation.org/history/) (last visited Nov. 21, 2026). Source record: `onondaga-nation-history-page`.
[^two-row]: *Two Row Wampum – Gaswéñdah*, Onondaga Nation, [onondaganation.org](https://www.onondaganation.org/culture/wampum/two-row-wampum-belt-guswenta/) (last visited Nov. 21, 2026). Source record: `onondaga-nation-two-row-wampum-page`.
[^onondaga-timeline]: *Timeline*, Onondaga Nation, [onondaganation.org](https://www.onondaganation.org/history/timeline/) (last visited Nov. 21, 2026). Source record: `onondaga-nation-timeline-page`.
[^onondaga-wampum]: *Wampum*, Onondaga Nation, [onondaganation.org](https://www.onondaganation.org/culture/wampum/) (last visited Nov. 21, 2026). Source record: `onondaga-nation-wampum-page`.
[^hcf-wampum]: *Wampum*, Haudenosaunee Confederacy, [haudenosauneeconfederacy.com](https://www.haudenosauneeconfederacy.com/wampum/) (last visited Nov. 21, 2026). Source record: `haudenosaunee-confederacy-wampum-page`.
[^oneida]: *Stories & Heritage*, Oneida Indian Nation, [oneidaindiannation.com](https://www.oneidaindiannation.com/stories-and-heritage) (last visited Nov. 21, 2026). Source record: `oneida-indian-nation-stories-and-heritage-page`.
[^ltbb]: *Anishinabe Justice and Peacemaking Traditions*, Little Traverse Bay Bands of Odawa Indians Judicial Branch, [ltbbodawa-nsn.gov](https://ltbbodawa-nsn.gov/judicial-branch/peacemaking/anishinabe-justice-and-peacemaking-traditions/) (last visited Nov. 21, 2026). Source record: `ltbb-anishinabe-justice-and-peacemaking-traditions`.
[^kake]: Organized Village of Kake, Keex' Kwaan Peacemaking Code § 1.01.010 (adopted July 2024), [kake-nsn.gov](https://kake-nsn.gov/wp-content/uploads/2026/03/Judicial-Peacemaking-Code.pdf) (accessed Nov. 21, 2026). Source record: `kake-keex-kwaan-peacemaking-code-2024`.
[^shi-books]: *SHI's Archives and Collections Department*, Sealaska Heritage Institute, [sealaskaheritage.org](https://sealaskaheritage.org/?p=5459) (last visited Nov. 21, 2026) (describing Rosita Worl, *Tlingit Law, American Injustice, and the Destruction of Tlingit Villages* (Sealaska Heritage 2020)). Source record: `sealaska-heritage-institute-publications-page`.
[^shi-exhibit]: Press Release, Sealaska Heritage Institute, SHI to Unveil Virtual Version of Exhibit (June 2, 2021), [sealaskaheritage.org](https://sealaskaheritage.org/?p=16574). Source record: `sealaska-heritage-2021-war-and-peace-virtual-exhibit`.
[^juneau]: Michael Lockett, *A Wound Still Bleeding: New Exhibit Lays Bare War and Peace in the Southeast*, Juneau Empire (Dec. 8, 2019), [juneauempire.com](https://www.juneauempire.com/news/a-wound-still-bleeding-new-exhibit-lays-bare-war-and-peace-in-the-southeast). Source record: `juneau-empire-2019-war-and-peace-exhibit`.
[^nn-guide]: Judicial Branch of the Navajo Nation, *Courts & Peacemaking in the Navajo Nation: A Public Guide*, [courts.navajo-nsn.gov](https://courts.navajo-nsn.gov/publicguide.htm) (last visited Nov. 21, 2026). Source record: `navajo-nation-judicial-branch-courts-and-peacemaking`. *G.M. v. F.A.* was seen only through a summary on the Turtle Talk blog, turtletalk.blog; it has no source record yet.
[^tcj]: Sharon Witmer, *Making Peace, the Navajo Way*, Tribal College J., Summer 1996, [tribalcollegejournal.org](https://tribalcollegejournal.org/making-peace-navajo/). Source record: `tribal-college-journal-1996-making-peace-navajo-way`.
[^ross]: *Ross v. Sulu*, No. AP-010-88 (Hopi App. Ct.) (date not shown on the copy), [tribal-institute.org](https://www.tribal-institute.org/cases/hopi/format_editing/ross.htm). Source record: `ross-v-sulu-hopi-appellate-court`.
[^hopi-cpo]: *Hopi Cultural Preservation Office*, The Hopi Tribe, [hopi-nsn.gov](https://www.hopi-nsn.gov/hopi-cultural-preservation/) (last visited Nov. 21, 2026). Source record: `hopi-cultural-preservation-office-page`.
[^lopez]: Danny Lopez, *My Story*, American Indian Language Development Institute, [aildi.arizona.edu](https://aildi.arizona.edu/sites/default/files/aildi-30-year-book-12-danny-lopez-my-story.pdf) (accessed Nov. 21, 2026). Source record: `lopez-my-story-aildi`.
[^rosebud]: *History & Culture*, Rosebud Sioux Tribe, [rosebudsiouxtribe-nsn.gov](https://www.rosebudsiouxtribe-nsn.gov/history-culture) (last visited Nov. 21, 2026). Source record: `rosebud-sioux-tribe-of-the-rosebud-india-history-culture`.
[^wolakota-sr]: Standing Rock Sioux Tribe, *Wolakota [the Lakota Way]: Information for Participants* (2024), [standingrock.org](https://standingrock.org/wp-content/uploads/2024/06/Wolakota-Information-for-ParticipantsEnglish.pdf). Source record: `standing-rock-wolakota-information-for-participants`.
[^othrp]: Omaha Tribal Historical Research Project, Inc., *Dancing for Peace* (2019), [omahatribe.com](https://omahatribe.com/wp-content/uploads/2025/01/DANCING-FOR-PEACE-1.pdf). Source record: `othrp-2019-dancing-for-peace`.
[^ute]: James Jefferson, Robert W. Delaney & Gregory C. Thompson, *The Southern Utes: A Tribal History* (Floyd A. O'Neil ed., Southern Ute Tribe 1972), [southernute-nsn.gov](https://www.southernute-nsn.gov/wp-content/uploads/sites/15/2025/10/The_Southern_Utes_A_Tribal_History-1.pdf). Source record: `jefferson-delaney-thompson-1972-southern-utes`.
[^cn-history]: *Cherokee Nation: History*, Cherokee Nation, [cherokee.gov](https://www.cherokee.gov/about-the-nation/history/) (last visited Nov. 21, 2026). Source record: `cherokee-nation-history-page`.
[^cn-culture]: *Cherokee Nation: Culture*, Cherokee Nation, [cherokee.gov](https://www.cherokee.gov/about-the-nation/culture/) (last visited Nov. 21, 2026). Source record: `cherokee-nation-culture-page`.
[^motcp]: *Cherokee History*, Museum of the Cherokee People, [motcp.org](https://motcp.org/learn/cherokee-history/) (last visited Nov. 21, 2026). Source record: `museum-of-the-cherokee-people-cherokee-history-page`.
[^semtribe]: *Green Corn Dance*, Seminole Tribe of Florida, [semtribe.com](https://www.semtribe.com/culture/green-corn-dance) (last visited Nov. 21, 2026). Source record: `seminole-tribe-of-florida-green-corn-dance-page`.
[^chickasaw]: *The Voices of Our Ancestors*, Chickasaw.tv, [chickasaw.tv](https://www.chickasaw.tv/episodes/winter-fire-season-1-episode-2-the-voices-of-our-ancestors) (last visited Nov. 21, 2026). Source record: `chickasaw-tv-winter-fire-voices-of-our-ancestors`.
[^paglinawan]: Kaʻaiʻai Paglinawan, *How the Hoʻopono Program Became a Family Legacy for Kaʻaiʻai Paglinawan*, Liliʻuokalani Trust (Sept. 9, 2024), [onipaa.org](https://onipaa.org/columns/how-the-hoopono-program-became-a-family-legacy-for-kaaiaiai-paglinawan). Source record: `liliuokalani-trust-2024-hoopono-family-legacy`.
[^nana]: Mary Kawena Pukui, E.W. Haertig & Catherine A. Lee, *Nānā I Ke Kumu (Look to the Source)*, vol. 1 (Hui Hānai 1972). Source record: `pukui-haertig-lee-1972-nana-i-ke-kumu-1`.
[^rvit]: *Round Valley Indian Tribes, Yurok Tribe Signs Landmark Treaty*, Round Valley Indian Tribes (Apr. 30, 2026), [rvit.org](https://www.rvit.org/news-story/round-valley-indian-tribes-yurok-tribe-signs-landmark-treaty-2026). Source record: `rvit-2026-yurok-treaty-of-friendship`.
[^cda]: *Coeur d'Alene Tribe* (home page timeline), [cdatribe-nsn.gov](https://www.cdatribe-nsn.gov/) (last visited Nov. 21, 2026). Source record: `cdatribe-nsn-home`.
[^mccaslin]: *Justice as Healing: Indigenous Ways* (Wanda D. McCaslin ed., Living Justice Press 2005). Source record: `mccaslin-2005-justice-as-healing`.
[^nielsen-zion]: *Navajo Nation Peacemaking: Living Traditional Justice* (Marianne O. Nielsen & James W. Zion eds., 2005). Source record: `nielsen-zion-2005-navajo-nation-peacemaking`.
[^tk-labels]: *TK Labels*, Local Contexts, [localcontexts.org](https://localcontexts.org/labels/traditional-knowledge-labels/) (last visited Nov. 21, 2026). Source record: `local-contexts-tk-labels`.
[^colville]: *Peacemaker Circle*, Confederated Tribes of the Colville Reservation, [cct-pmc.com](https://www.cct-pmc.com/peacemaker-circle) (last visited Nov. 21, 2026). Source record: `colville-peacemaker-circle-page`.
[^wilton]: *Tribal Court*, Wilton Rancheria, [wiltonrancheria-nsn.gov](https://www.wiltonrancheria-nsn.gov/tribal-government/tribal-court/) (last visited Nov. 21, 2026). Source record: `wilton-rancheria-tribal-court-page`.
[^ho-chunk]: *Traditional Court*, Ho-Chunk Nation, [ho-chunknation.com](https://ho-chunknation.com/government/judicial-branch/courts/traditional-court-2/) (last visited Nov. 21, 2026). Source record: `ho-chunk-traditional-court-page`.
[^yurok]: *Tribal Court*, Yurok Tribe, [yuroktribe.org](https://www.yuroktribe.org/tribal-court) (last visited Nov. 21, 2026). Source record: `yurok-tribe-tribal-court-page`.
[^fletcher]: Matthew L.M. Fletcher, *Anishinaabe Law and the Round House*, Alb. Gov't L. Rev. (volume and page to confirm), [albanygovernmentlawreview.org](https://www.albanygovernmentlawreview.org/api/v1/articles/23983-anishinaabe-law-and-the-round-house.pdf). Source record: `fletcher-anishinaabe-law-and-the-round-house`.
[^red-lake]: *Tribal History & Historical Photos*, Red Lake Nation, [redlakenation.org](https://www.redlakenation.org/tribal-history-historical-photos/) (last visited Nov. 22, 2026). Source record: `red-lake-nation-tribal-history-page`.
[^cayuga]: *History & Culture*, Cayuga Nation, [cayuganation-nsn.gov](https://cayuganation-nsn.gov/history-culture/) (last visited Nov. 22, 2026). Source record: `cayuganation-nsn-history-culture`.
[^srmt]: *Culture and History*, Saint Regis Mohawk Tribe, [srmt-nsn.gov](https://www.srmt-nsn.gov/culture-and-history) (last visited Nov. 22, 2026). Source record: `saint-regis-mohawk-tribe-culture-and-history-page`.
[^clusi]: *41st Restoration Celebration Puts Spotlight on 20th Anniversary of Peacegiving Court*, The Voice of CLUSI (Confederated Tribes of Coos, Lower Umpqua & Siuslaw Indians), Nov. 2025, at 1, [ctclusi.org](https://ctclusi.org/wp-content/uploads/2025/10/FINAL-November-2025-for-web.pdf). Source record: `ctclusi-2025-voice-peacegiving-court-anniversary`.
[^cow-creek]: *Mark Your Calendars: Peacemaker Training Session*, Cow Creek Band of Umpqua Tribe of Indians, [cowcreek-nsn.gov](https://www.cowcreek-nsn.gov/mark-your-calendars-peacemaker-training-session/) (last visited Nov. 22, 2026). Source record: `cow-creek-peacemaker-training-2024`.
[^jemez-pecos]: Christopher Toya, *Pecos Pueblo History*, Pueblo of Jemez, [jemezpueblo.org](https://www.jemezpueblo.org/about/pecos-pueblo/) (last visited Nov. 22, 2026). Source record: `pueblo-of-jemez-about-pecos-pueblo`.
[^jemez-history]: *History and Culture*, Pueblo of Jemez, [jemezpueblo.org](https://www.jemezpueblo.org/about/history-and-culture/) (last visited Nov. 22, 2026) (text credited to William Whatley, 1993, edited by the Pueblo of Jemez Administration). Source record: `jemez-history-and-culture`.
[^taos]: *Water Rights*, Taos Pueblo, [taospueblo.com](https://taospueblo.com/community/water-rights/) (last visited Nov. 22, 2026). Source record: `pueblo-of-taos-water-rights-page`.
[^semtribe-frog]: Betty Mae Jumper, *Little Frog*, in *A Legendary Storyteller*, Seminole Tribe of Florida, [semtribe.com](https://semtribe.com/culture/a-legendary-storyteller) (last visited Nov. 22, 2026) (excerpt from her book *Legends of the Seminoles*). Source record: `seminole-tribe-of-florida-legendary-storyteller-page`.
[^oneida-clans]: *How the Clans were Chosen*, Oneida Indian Nation, [oneidaindiannation.org](https://www.oneidaindiannation.org/how-the-clans-were-chosen) (last visited Nov. 22, 2026). Source record: `oneida-indian-nation-how-the-clans-were-chosen`.
[^oneida-my-home]: *My Home: An Oneida Indian Legend*, Oneida Indian Nation, [oneidaindiannation.com](https://www.oneidaindiannation.com/news-and-media-my-home-an-oneida-indian-legend) (last visited Nov. 22, 2026). Source record: `oneida-indian-nation-my-home-legend`.
[^hcf-creation]: *Confederacy's Creation*, Haudenosaunee Confederacy, [haudenosauneeconfederacy.com](https://www.haudenosauneeconfederacy.com/confederacys-creation/) (last visited Nov. 22, 2026). Source record: `haudenosaunee-confederacy-creation-page`.
[^cpn-winter]: *Winter Storytelling*, Hownikan (Citizen Potawatomi Nation), Nov.-Dec. 2025, [potawatomi.org](https://www.potawatomi.org/wp-content/uploads/Hownikan-November-December-2025-Digital.pdf). Source record: `citizen-potawatomi-nation-hownikan-2025-winter-storytelling`.
[^srpmic-winter]: *O'odham Lore Shared at Winter Storytelling Event*, O'odham Action News (Salt River Pima-Maricopa Indian Community), [oan.srpmic-nsn.gov](https://oan.srpmic-nsn.gov/oodham-lore-shared-at-winter-storytelling-event/) (last visited Nov. 22, 2026). Source record: `srpmic-oan-oodham-lore-winter-storytelling`.
[^gric-winter]: *Ho'ok A'aga: Winter Storytelling 2026*, Gila River Indian News, [gricnews.org](https://www.gricnews.org/index.php/2026-articles/hook-aaga-winter--storytelling) (last visited Nov. 22, 2026). Source record: `gila-river-indian-news-2026-hook-aaga-winter-storytelling`.
[^lummi-salmon]: Jewell Praying Wolf James, *Salmon Woman and Her Children* and *Bear and the Steelhead*, Lummi Culture Protection Committee (Feb. 4, 1992), [lummi-nsn.gov](https://www.lummi-nsn.gov/userfiles/190_Story%20of%20Conservation%20of%20the%20Salmon(1).pdf) (accessed Nov. 22, 2026). Source record: `lummi-nation-1992-salmon-woman-and-bear-and-the-steelhead`.
[^thompson]: Lucy Thompson (Che-na-wah Weitch-ah-wah), *To the American Indian* 43–44 (Cummins Print Shop 1916), [archive.org](https://archive.org/details/toamericanindian01thom). Source record: `thompson-1916-to-the-american-indian`.
[^ute-legends]: *Legends and Children's Stories of the Ute Tribe*, Ute Mountain Ute Tribe (1999), [utemountainute.com](https://utemountainute.com/legends.htm) (last visited Nov. 22, 2026). Source record: `ute-mountain-ute-tribe-legends-and-childrens-stories-page`.
[^parker]: Arthur C. Parker, *Seneca Myths and Folk Tales* 309–11 (Buffalo Historical Society Publications vol. 27, 1923), [archive.org](https://archive.org/details/senecamythsfolkt00park); the winter custom is in the introduction. Source record: `parker-1923-seneca-myths-and-folk-tales`.
[^karuk-winter]: *Nanu'ávaha Third Grade Lesson 4: Karuk Oral Tradition: Coyote's Journey*, Karuk Tribe, Sípnuuk, [sipnuuk.karuk.us](https://sipnuuk.karuk.us/digital-heritage/nanu%C3%A1vaha-third-grade-lesson-4-karuk-oral-tradition-coyotes-journey) (last visited Nov. 22, 2026). Source record: `karuk-tribe-sipnuuk-coyotes-journey-lesson`.
[^zitkala]: Zitkala-Ša, *Old Indian Legends* 25–33, 59–74 (Ginn & Co. 1901), [archive.org](https://archive.org/details/oldindianlegends00zitkrich). Source record: `zitkala-sa-1901-old-indian-legends`.
[^apess]: William Apes [Apess], *Indian Nullification of the Unconstitutional Laws of Massachusetts, Relative to the Marshpee Tribe* 20–21, 30–36 (Press of Jonathan Howe 1835), [archive.org](https://archive.org/details/indiannullificat00apesuoft). Source record: `apess-1835-indian-nullification`.
[^joseph]: Young Joseph, *An Indian's Views of Indian Affairs*, 128 N. Am. Rev. 412, 415–20 (1879), [archive.org](https://archive.org/details/sim_north-american-review_1879-04_128_269). Source record: `joseph-1879-an-indians-views-of-indian-affairs`.
[^blackhawk]: *Life of Ma-ka-tai-me-she-kia-kiak or Black Hawk* 27–29 (J. B. Patterson ed., Cincinnati 1833), [archive.org](https://archive.org/details/GR_313). Source record: `black-hawk-1833-life-of-ma-ka-tai-me-she-kia-kiak`.
[^hopkins]: Sarah Winnemucca Hopkins, *Life Among the Piutes: Their Wrongs and Claims* 52–54 (Mrs. Horace Mann ed., 1883), [archive.org](https://archive.org/details/GR_1950). Source record: `hopkins-1883-life-among-the-piutes`.
[^blackbird]: Andrew J. Blackbird, *History of the Ottawa and Chippewa Indians of Michigan* 50–52 (Ypsilantian Job Printing House 1887), [archive.org](https://archive.org/details/historyofottawac00blac). Source record: `blackbird-1887-history-of-the-ottawa-and-chippewa-indians-of-michigan`.
[^bluestar]: Zitkala-Ša, *The Widespread Enigma Concerning Blue-Star Woman*, in *American Indian Stories* 159–82 (Hayworth Publishing House 1921), [archive.org](https://archive.org/details/americanindianst01zitk). Source record: `zitkala-sa-1921-american-indian-stories`.
