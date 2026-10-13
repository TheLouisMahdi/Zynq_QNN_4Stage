# Compatibility entrypoint. Baseline is Vitis 2023.2; no Eclipse template needed.
set script [file normalize [file join [file dirname [info script]] build_arm.py]]
if {[catch {exec python $script >@ stdout 2>@ stderr} detail]} { error "ARM build failed: $detail" }
exit
