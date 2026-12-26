tail -9 logs/scene.log|cut -c1-220
f=$(sed -n 's/.*Logging to file: //p' logs/scene.log|tail -1)
if [ -f "$f" ];then tail -4 "$f"|cut -c1-250;fi
