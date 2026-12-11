#!/bin/bash
# Monitor EAS build and download APK when ready

BUILD_ID="54f72ee2-b457-48ba-ac66-ec87818bbc48"
MAX_WAIT_MINUTES=20
CHECK_INTERVAL_SEC=30

echo "Monitoring EAS build $BUILD_ID..."
echo "Max wait: $MAX_WAIT_MINUTES minutes"
echo "Check interval: ${CHECK_INTERVAL_SEC}s"
echo ""

elapsed=0
while [ $elapsed -lt $((MAX_WAIT_MINUTES * 60)) ]; do
  status=$(eas build:view $BUILD_ID --json 2>/dev/null | python3 -c "
import sys, json
try:
  data = json.load(sys.stdin)
  print(data.get('status', 'unknown'))
except:
  print('error')
" 2>/dev/null)

  case "$status" in
    finished)
      echo "✅ Build completed successfully!"
      
      # Get artifact URL
      artifact_url=$(eas build:view $BUILD_ID --json 2>/dev/null | python3 -c "
import sys, json
try:
  data = json.load(sys.stdin)
  artifacts = data.get('artifacts', {})
  url = artifacts.get('buildUrl', '')
  print(url)
except:
  pass
" 2>/dev/null)
      
      if [ -n "$artifact_url" ]; then
        echo "Downloading APK from $artifact_url"
        output_file="ai-stock-predictor-v1.0.0.apk"
        curl -L -o "$output_file" "$artifact_url"
        echo ""
        echo "✅ APK downloaded: $(pwd)/$output_file"
        echo "File size: $(du -h "$output_file" | cut -f1)"
        echo ""
        echo "To install on Android device:"
        echo "  adb install $output_file"
        echo ""
        echo "Or transfer to phone and install manually."
      else
        echo "⚠️  Build finished but APK URL not found. Check:"
        echo "https://expo.dev/accounts/primeap23/projects/ai-stock-predictor/builds/$BUILD_ID"
      fi
      exit 0
      ;;
    
    errored|canceled)
      echo "❌ Build failed with status: $status"
      echo "View logs: https://expo.dev/accounts/primeap23/projects/ai-stock-predictor/builds/$BUILD_ID"
      exit 1
      ;;
    
    "in progress"|queued|"in queue"|pending)
      mins=$((elapsed / 60))
      echo "[$mins min] Build status: $status"
      ;;
    
    *)
      echo "[$((elapsed / 60)) min] Unknown status: $status"
      ;;
  esac
  
  sleep $CHECK_INTERVAL_SEC
  elapsed=$((elapsed + CHECK_INTERVAL_SEC))
done

echo "⏱  Timeout reached ($MAX_WAIT_MINUTES min). Build is still running."
echo "Check status manually:"
echo "  eas build:list --platform android"
echo "Or visit: https://expo.dev/accounts/primeap23/projects/ai-stock-predictor/builds/$BUILD_ID"
exit 2
