# This is a script meant to cover the evaporation scenarios specifically at St Mary Sugar

# Description of the two common scenarios, non washout days

"""Pre evaporator No 3 takes in all of the juice, the juice is distributed to 'Pre' 1, 'Pre' 2, and Set 3.
The 'Pre' 1 & 2 are in reality first effects of a quad, and Set 3 is a triple effect. However, the vapor distribution 
is what makes things a bit non orthodox. For ease of language, we will call Set 1 our 'Pre 1' --> Set 1, which is really a quadruple 
effect set with each effect 25000 ft2 per effect, the first effect ('Pre 1') bleeds some V1 to equipment. We will call Set 2 our 
'Pre 2' --> Set 2 which is another quadruple effect with each effect 12000 ft2 per effect and the first effect is also bleeding Vapors.
Set 3 is a triple effect with the square footages at 11000, 9000, 9000 respectively. The only complication there is the fact
that sometimes we run the triple on exhaust, making it a true triple effect; at other times we run it with V1, meaning its 
a quad in the sense that it accepts V1 from Pre 3, but all of the juice enters into Pre 3 then gets distributed from there between
sets 1, 2, & 3. So the solver simply needs to be set up similar to the current solver in main.py, except we need to let the V1 
totalizer to include the steam supplied to Set 3 if it is on V1, and disregard it for exhaust consumption. Likewise, if Set 3
is on Exhaust, we need to include its steam consumption in the exhaust totlizer and disregard it in the V1 totalizer. If it is desired
to turn this into a more generalized solver, we could toggle what type of steam each set takes in, Exhaust or V1, then allow it to 
solve. A loop of about 3-5 iterations should allow convergence of a guessed V1 pressure and the calculated V1 pressure. Safety
parameters need to be put in place for the final code to not allow the user to put every set on V1 unless a Pre is online."""

# Sudo Code

# import the neccesary classes and functions

from SugarStream import SugarStream
from SteamStream import SteamStream, EvaporatorSteam
from EvaporatorSet import sets_to_excel, EvaporatorSet
from multi_effect_solver_vers_2 import solve_evaporator_sets
from PreEvaporator import PreEvaporator
from evaporator_functions import shortcut_evaporator_steam

# create the juice and evaporator steam objects
grinding_rate = 700 # tph cane
juice = SugarStream(brix=14, purity=88, flow_lb_per_hr=grinding_rate*2000, temp_deg_F=205, pressure_psia=40)
exhaust_psia = 14 + 14.7
V1_psia = 5 + 14.7
steam_demand_heaters = grinding_rate * 287.2
steam_demand_pans = steam_demand_heaters # about the same

# Copy and paste the boiler plate directly from main.py or the streamlit file. Edit from there
# Just start with scenario 1 here, Set 3 on Vapors, then worry about other scenarios later
# Run it, check the outputs vs the Rilleaux shortcut method and use common sense for pressures and temps

V1_demand = steam_demand_heaters + steam_demand_pans # initial V1 demand

# Start loop here
for i in range(20):

    bleed_split_fractions = [80, 15, 5] # Pre 3, Set 1, Set 2 bleed respectively
    bleed_list = [V1_demand * frac / 100 for frac in bleed_split_fractions]


    Pre_3 = PreEvaporator(
        juice_in=juice,
        supply_steam=EvaporatorSteam(exhaust_psia),
        vapor_bleed_lb_per_hr=bleed_list[0],
        area_ft2=35000,
    )
    pre_juice = Pre_3.juice_out # for clarity
    V1_psia = Pre_3.vapor_pressure_psia

    Set_1_areas = [25000, 25000, 25000, 25000]
    Set_2_areas = [12000, 12000, 12000, 12000]
    Set_3_areas = [11000, 9000, 9000]

    if i == 0:
        juice_frac_split = [60, 20, 20]
        juice_flow_list = [pre_juice.flow_lb_per_hr * frac / 100 for frac in juice_frac_split]
        juice_object_list = [SugarStream.copy(pre_juice, flow_lb_per_hr=flow) for flow in juice_flow_list]
    else:
        n_sets = len(evap_list)
        u_vals = [s.U_ratio_avg for s in evap_list]
        u_avg = sum(u_vals) / n_sets

        # Update all-but-last fractions; last set gets the remainder
        new_fracs = []
        for i in range(n_sets - 1):
            ratio = u_avg / u_vals[i] if u_vals[i] != 0 else 1.0
            new_fracs.append(juice_frac_split[i] / 100 * (ratio ** 0.2))
        new_fracs.append(max(0.0, 1.0 - sum(new_fracs)))
        fracs = new_fracs
        juice_frac_split = [frac * 100 for frac in fracs]
        juice_flow_list = [pre_juice.flow_lb_per_hr * frac / 100 for frac in juice_frac_split]
        juice_object_list = [SugarStream.copy(pre_juice, flow_lb_per_hr=flow) for flow in juice_flow_list]

        print(fracs)


    Set_1 = EvaporatorSet(
                juice_in=juice_object_list[0],
                supply_steam=EvaporatorSteam(exhaust_psia),
                last_effect_pressure_psia=2.4,
                target_brix_out=65,
                effect_areas_ft2=Set_1_areas,
                vapor_bleeds=[bleed_list[1]],
                name="Pre 1--> Set 1  25k per effect",
            )
    Set_1.adjust_pressure_profile()

    Set_2 = EvaporatorSet(
                juice_in=juice_object_list[1],
                supply_steam=EvaporatorSteam(exhaust_psia),
                last_effect_pressure_psia=2.4,
                target_brix_out=65,
                effect_areas_ft2=Set_2_areas,
                vapor_bleeds=[bleed_list[2]],
                name="Pre 2--> Set 2  12k per effect",
            )
    Set_2.adjust_pressure_profile()

    Set_3 = EvaporatorSet(
                juice_in=juice_object_list[2],
                supply_steam=EvaporatorSteam(V1_psia),
                last_effect_pressure_psia=2.4,
                target_brix_out=65,
                effect_areas_ft2=Set_3_areas,
                name="Set 3 Triple, 11k, 9k, 9k",
            )
    Set_3.adjust_pressure_profile()

    evap_list = [Set_1, Set_2, Set_3]


    V1_demand = steam_demand_heaters + steam_demand_pans + Set_3.supply_steam.flow_lb_per_hr # update V1 demand

# Afterwards, do a rigorous check of the outputs

Pre_3.generate_pfd()
Set_1.generate_pfd()
Set_2.generate_pfd()
Set_3.generate_pfd()
