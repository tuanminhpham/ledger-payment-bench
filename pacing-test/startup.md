# Startup exception for 7108

The initial job for schedule 7108 remained in the guest image build step after the other eleven jobs had supplied complete measurement bundles. It had not started payment measurements. At more than ten minutes into the twenty-minute job, a second runner was requested for this schedule alone. The payment program, model, settings, seed, trial order and analysis remain frozen. The workflow still runs all twelve schedules on a manual launch.

Use the original run if it produces a valid measurement bundle within its original timeout. Otherwise use the replacement and report the failed startup. Never average the two, select between them by any outcome, or change the number of analyzed schedules. This exception only addresses an infrastructure stall.
