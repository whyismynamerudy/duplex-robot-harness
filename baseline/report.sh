for i in {1..35};do
 if ! tmux has-session -t duplex-scene 2>/dev/null || grep -qE 'unhandled exception|SCENE_CHECK_PASS|^Traceback' logs/scene.log;then break;fi
 sleep 1
done
grep -B7 -E '^[A-Za-z]+Error:|SCENE_CHECK_PASS' logs/scene.log |tail -11|cut -c1-205
tail -3 logs/scene.log|cut -c1-170
