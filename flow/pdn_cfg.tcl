# Copyright 2025 LibreLane Contributors
#
# Adapted from OpenLane
#
# Copyright 2020-2022 Efabless Corporation
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# tiny_nfc: LibreLane 3.0.14 default pdn_cfg.tcl, with the macro grid connecting the core met4 stripes
# to macro power pins on met3 (nfc_afe_ana has VDD/VSS straps on met3 along its top/bottom edges)
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
source $::env(SCRIPTS_DIR)/openroad/common/set_global_connections.tcl
# tiny_nfc v7: works across LibreLane versions. Variables that a given version does not export (for example
# PDN_ENABLE_PINS, missing in the iic-osic-tools 2025.07 release) fall back to the classic-flow default.
proc ev {name default} {
    if { [info exists ::env($name)] && $::env($name) ne "" } { return $::env($name) }
    return $default
}
set_global_connections
global_connect

set secondary []
foreach vdd $::env(VDD_NETS) gnd $::env(GND_NETS) {
    if { $vdd != $::env(VDD_NET)} {
        lappend secondary $vdd

        set db_net [[ord::get_db_block] findNet $vdd]
        if {$db_net == "NULL"} {
            set net [odb::dbNet_create [ord::get_db_block] $vdd]
            $net setSpecial
            $net setSigType "POWER"
        }
    }

    if { $gnd != $::env(GND_NET)} {
        lappend secondary $gnd

        set db_net [[ord::get_db_block] findNet $gnd]
        if {$db_net == "NULL"} {
            set net [odb::dbNet_create [ord::get_db_block] $gnd]
            $net setSpecial
            $net setSigType "GROUND"
        }
    }
}

set_voltage_domain -name CORE -power $::env(VDD_NET) -ground $::env(GND_NET) \
    -secondary_power $secondary



if { [ev PDN_MULTILAYER 0] == 1 } {

    set arg_list [list]
    if { [ev PDN_ENABLE_PINS 1] } {
        lappend arg_list -pins "[ev PDN_VERTICAL_LAYER met4] [ev PDN_HORIZONTAL_LAYER met5]"
    }

    define_pdn_grid \
        -name stdcell_grid \
        -starts_with POWER \
        -voltage_domain CORE \
        {*}$arg_list

    set arg_list [list]
    if { [ev PDN_EXTEND_TO core_ring] == "core_ring" } { lappend arg_list -extend_to_core_ring }
    if { [ev PDN_EXTEND_TO core_ring] == "boundary" } { lappend arg_list -extend_to_boundary }

    add_pdn_stripe \
        -grid stdcell_grid \
        -layer [ev PDN_VERTICAL_LAYER met4] \
        -width [ev PDN_VWIDTH 1.6] \
        -pitch [ev PDN_VPITCH 80] \
        -offset [ev PDN_VOFFSET 5] \
        -spacing [ev PDN_VSPACING 1.7] \
        -starts_with POWER \
        {*}$arg_list

    add_pdn_stripe \
        -grid stdcell_grid \
        -layer [ev PDN_HORIZONTAL_LAYER met5] \
        -width [ev PDN_HWIDTH 1.6] \
        -pitch [ev PDN_HPITCH 80] \
        -offset [ev PDN_HOFFSET 5] \
        -spacing [ev PDN_HSPACING 1.7] \
        -starts_with POWER \
        {*}$arg_list

    add_pdn_connect \
        -grid stdcell_grid \
        -layers "[ev PDN_VERTICAL_LAYER met4] [ev PDN_HORIZONTAL_LAYER met5]"
} else {

    set arg_list [list]
    if { [ev PDN_ENABLE_PINS 1] } {
        lappend arg_list -pins "[ev PDN_VERTICAL_LAYER met4]"
    }

    define_pdn_grid \
        -name stdcell_grid \
        -starts_with POWER \
        -voltage_domain CORE \
        {*}$arg_list

    set arg_list [list]
    if { [ev PDN_EXTEND_TO core_ring] == "core_ring" } { lappend arg_list -extend_to_core_ring }
    if { [ev PDN_EXTEND_TO core_ring] == "boundary" } { lappend arg_list -extend_to_boundary }

    # tiny_nfc v7: met4 stripe pairs (VDPWR at x, VGND at x + width + spacing) at explicit positions so that no
    # stripe crosses a MIM cap of either macro: digital region x = 5 / 60 / 112, AFE macro v4 side zones
    # (macro at x = 130: zones 130..138 and 210..218) x = 131.4 / 211.4, envelope macro left region (cap-free,
    # macro at x = 224) x = 239.4. All stripes are full height (TT power-pin rule).
    # -offset is relative to the core origin (x = 1.96 um on the TT 2x2 template: v6 offset 128.34 -> 130.30);
    # run_v7.sh checks the stripe positions in the routed DEF.
    foreach x {3.04 58.04 110.04 129.44 209.44 237.44} {
        add_pdn_stripe \
            -grid stdcell_grid \
            -layer [ev PDN_VERTICAL_LAYER met4] \
            -width [ev PDN_VWIDTH 1.6] \
            -pitch [ev PDN_VPITCH 80] \
            -offset $x \
            -spacing [ev PDN_VSPACING 1.7] \
            -number_of_straps 1 \
            -starts_with POWER \
            {*}$arg_list
    }
}

# Adds the standard cell rails if enabled.
if { [ev PDN_ENABLE_RAILS 1] == 1 } {
    add_pdn_stripe \
        -grid stdcell_grid \
        -layer [ev PDN_RAIL_LAYER met1] \
        -width [ev PDN_RAIL_WIDTH 0.48] \
        -followpins

    add_pdn_connect \
        -grid stdcell_grid \
        -layers "[ev PDN_RAIL_LAYER met1] [ev PDN_VERTICAL_LAYER met4]"
}


# Adds the core ring if enabled.
if { [ev PDN_CORE_RING 0] == 1 } {
    if { [ev PDN_MULTILAYER 0] == 1 } {
        set arg_list [list]
        if { [ev PDN_CORE_RING_ALLOW_OUT_OF_DIE 0] } { lappend arg_list -allow_out_of_die }
        if { [ev PDN_CORE_RING_CONNECT_TO_PADS 0] } { lappend arg_list -connect_to_pads }
        if { [ev PDN_EXTEND_TO core_ring] == "boundary" } { lappend arg_list -extend_to_boundary }

        set pdn_core_vertical_layer [ev PDN_VERTICAL_LAYER met4]
        set pdn_core_horizontal_layer [ev PDN_HORIZONTAL_LAYER met5]

        if { [info exists ::env(PDN_CORE_VERTICAL_LAYER)] } {
            set pdn_core_vertical_layer $::env(PDN_CORE_VERTICAL_LAYER)
        }

        if { [info exists ::env(PDN_CORE_HORIZONTAL_LAYER)] } {
            set pdn_core_horizontal_layer $::env(PDN_CORE_HORIZONTAL_LAYER)
        }

        add_pdn_ring \
            -grid stdcell_grid \
            -layers "$pdn_core_vertical_layer $pdn_core_horizontal_layer" \
            -widths "$::env(PDN_CORE_RING_VWIDTH) $::env(PDN_CORE_RING_HWIDTH)" \
            -spacings "$::env(PDN_CORE_RING_VSPACING) $::env(PDN_CORE_RING_HSPACING)" \
            -core_offset "$::env(PDN_CORE_RING_VOFFSET) $::env(PDN_CORE_RING_HOFFSET)" \
            {*}$arg_list

        if { [info exists ::env(PDN_CORE_VERTICAL_LAYER)] } {
            add_pdn_connect \
                -grid stdcell_grid \
                -layers "$::env(PDN_CORE_VERTICAL_LAYER) [ev PDN_HORIZONTAL_LAYER met5]"
        }

        if { [info exists ::env(PDN_CORE_HORIZONTAL_LAYER)] } {
            add_pdn_connect \
                -grid stdcell_grid \
                -layers "$::env(PDN_CORE_HORIZONTAL_LAYER) [ev PDN_VERTICAL_LAYER met4]"
        }

        if { [info exists ::env(PDN_CORE_VERTICAL_LAYER)] && [info exists ::env(PDN_CORE_HORIZONTAL_LAYER)] } {
            add_pdn_connect \
                -grid stdcell_grid \
                -layers "$::env(PDN_CORE_VERTICAL_LAYER) $::env(PDN_CORE_HORIZONTAL_LAYER)"
        }

    } else {
        throw APPLICATION "PDN_CORE_RING cannot be used when PDN_MULTILAYER is set to false."
    }
}

# both analog macros: their met3 VDD (top) / VSS (bottom) edge straps connect to every core met4 stripe that
# crosses them (u_ana: x = 131.4 / 211.4 side zones; u_env: x = 239.4)
define_pdn_grid \
    -macro \
    -instances "u_ana u_env" \
    -name macro \
    -starts_with POWER \
    -halo "[ev PDN_HORIZONTAL_HALO 10] [ev PDN_VERTICAL_HALO 10]"

add_pdn_connect \
    -grid macro \
    -layers "met3 [ev PDN_VERTICAL_LAYER met4]"
