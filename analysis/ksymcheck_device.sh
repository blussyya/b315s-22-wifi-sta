#!/system/bin/busybox sh
# Extract just kernel symbol names, then single-pass compare
busybox awk '{print $3}' /proc/kallsyms | busybox sort -u > /online/ksyms.txt
busybox grep -F -x -v -f /online/ksyms.txt /online/need_k.txt > /online/missing_k.txt
echo "RESULT: need=$(busybox wc -l < /online/need_k.txt) missing=$(busybox wc -l < /online/missing_k.txt)"
