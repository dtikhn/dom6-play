-- A small mod for the compiler tests (plan 20). Every block exercises one rule.
#modname "Tiny A"
#description "test mod"
#version 1.00

#newweapon 1200
#copyweapon 1 -- Spear
#name "Test Spear"
#dmg 9
#end

#newarmor 450
#copyarmor 1 -- Buckler
#name "Test Buckler"
#prot 7
#end

#newmonster 9000
#copystats 1 -- Logrian Slinger
#name "Tiny Warrior"
#descr "A tiny warrior.
It has a second line."
#gcost 33
#clearweapons
#weapon "Test Spear"
#armor "Test Buckler"
#itemslots 860678 -- 2 hands, bow, head, body, 2 misc
#end

#selectmonster "Tiny Warrior"
#hp 17
#end

#newmonster 9001
#name "Tiny Echo"
#descr "You shouldn't be able to see this monster"
#stealthy 1000
#immobile
#mapmove 0
#end

#newmonster 9002
#copystats 250 -- Frost Father
#name "Tiny God"
#gcost 120
#pathcost 30
#startdom 2
#clearmagic
#magicskill 0 2
#custommagic 2432 150 -- F/A/W/E linked +1 at 50%
#end

#selectmonster 250 -- Frost Father: price changed
#gcost 200
#end

#newspell
#copyspell "Flare"
#name "Tiny Bolt"
#researchlevel 2
#end

#newspell
#name "Tiny Ritual"
#descr "Summons a tiny warrior."
#school 0
#researchlevel 3
#path 0 6
#pathlevel 0 2
#effect 10001
#damage 9000
#fatiguecost 500
#nreff 1
#restricted 5
#end

#newspell
#name "Tiny Step"
#school 4
#researchlevel 0
#path 0 4
#pathlevel 0 1
#effect 10019
#fatiguecost 100
#provrange 2
#onlyatsite "Tiny Shrine"
#onlymnr "Tiny Warrior"
#end

#newspell
#name "Tiny Hidden"
#school -1
#researchlevel 0
#effect 10048
#damage -1
#end

#selectitem 760
#name "Tiny Ring"
#descr "A ring."
#type 8
#constlevel 2
#mainpath 0
#mainlevel 1
#end

#newsite 1750
#name "Tiny Shrine"
#path 9
#level 0
#rarity 5
#gems 0 2
#homecom "Tiny Warrior"
#end

#selectbless "Superior Morale"
#cost0 3
#path1 6
#cost1 1
#end

#selectnation 5 -- EA Arcoscephale
#clearrec
#addrecunit "Tiny Warrior"
#addreccom 9000
#forestrec 1
#addgod "Tiny God"
#delgod 606 -- Great Mother
#cheapgod20 "Tiny God"
#startsite "Tiny Shrine"
#moreorder 1
#fireblessbonus 2
#templecost 250
#end

#selectnation 6 -- EA Mekone
#era 0
#end

#newevent
#rarity 5
#req_rare 1
#msg "Something happens."
#end
