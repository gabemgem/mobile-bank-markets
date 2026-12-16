import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import org.nlogo.headless.HeadlessWorkspace;

/** Resource matching, guaranteed service, fixed geography, staffing, routing and loan ledgers. */
public class InterventionChecks {
    static HeadlessWorkspace w;
    static void cmd(String code) throws Exception { w.command(code); }
    static void check(String code) throws Exception {
        if (!Boolean.TRUE.equals(w.report(code))) throw new AssertionError(code + " / " + w.report("(list requested-count served-count closure-failed-count cash-failed-count efloat-failed-count (count kiosks with [aggregator-served?]))"));
    }
    static void ledger() throws Exception {
        cmd("set initial-cash sum [cash] of kiosks set initial-efloat sum [efloat] of kiosks");
    }
    static void fixture() throws Exception {
        cmd("initialize-controls set number-of-kiosks 5 set network-density 0 set requests-per-tick 0 "
            + "set external-mode \"Disabled\" setup ask kiosk 0 [create-relationships-with (turtle-set kiosk 1 kiosk 2 kiosk 3)]");
    }
    static void routing() throws Exception {
        fixture();
        cmd("ask kiosk 0 [set cash 100 set efloat 900 setxy -14 -14] "
            + "ask kiosk 1 [set cash 900 set efloat 100 setxy 14 14] "
            + "ask kiosk 2 [set participating? false] ask kiosk 3 [set participating? false]");
        ledger();
    }
    static void compareBaseline(String previous, String current) throws Exception {
        HeadlessWorkspace old = HeadlessWorkspace.newInstance();
        HeadlessWorkspace now = HeadlessWorkspace.newInstance();
        try {
            old.open(previous); now.open(current);
            String metrics = "(list (percent-served -1) (served-count) (initiated-count) (settled-value) "
                + "(subsidy-spent) (commissions-earned) (closed-kiosk-ticks) (sum [cash] of kiosks) "
                + "(sum [efloat] of kiosks) (map [k -> (list ([xcor] of k) ([ycor] of k) ([demand-weight] of k))] (sort kiosks)))";
            for(int seed:new int[]{11,22,33}) {
                String setup = "initialize-controls set number-of-kiosks 12 set network-density 0.4 set model-seed "
                    + seed + " set external-access-percent 50 set commission-subsidy-percent 50 setup repeat 200 [go] check-accounting";
                old.command(setup); now.command(setup);
                if(!old.report(metrics).equals(now.report(metrics))) throw new AssertionError("Disabled interventions changed original trajectories, seed " + seed);
            }
        } finally { old.dispose(); now.dispose(); }
    }
    public static void main(String[] args) throws Exception {
        StringBuilder hash=new StringBuilder();
        for(byte b:MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(Paths.get(args[0])))) hash.append(String.format("%02x",b));
        if(!hash.toString().equals("105129cf36d2ff9fa4aeaab961b3f581586860cf30bcffe7a3474b11a1be70da")) throw new AssertionError("V1 changed");
        compareBaseline(args[2],args[1]);
        w=HeadlessWorkspace.newInstance();
        try {
            w.open(args[1]);
            fixture();
            Object positions=w.report("map [k -> (list [xcor] of k [ycor] of k)] sort kiosks");
            cmd("set cash-hub-mode \"Tenfold\" initialize-interventions");
            check("[cash-hub?] of kiosk 0 and [cash] of kiosk 0 = 5000");
            check("sum [cash] of kiosks = 7000 and sum [efloat] of kiosks = 7000 and count relationships = 3");
            if(!positions.equals(w.report("map [k -> (list [xcor] of k [ycor] of k)] sort kiosks"))) throw new AssertionError("Hub changed geography");
            fixture();cmd("set cash-hub-mode \"Spread capital\" initialize-interventions");
            check("all? kiosks [cash = 1400 and efloat = 1400] and not any? kiosks with [cash-hub?]");
            fixture();cmd("set cash-hub-mode \"Tenfold\" set cash-hub-selection \"Lowest degree\" initialize-interventions");
            check("[cash-hub?] of kiosk 4");

            fixture();cmd("set cash-hub-mode \"Unlimited\" initialize-interventions ask kiosk 0 [set cash 0]");ledger();
            cmd("ask kiosk 0 [serve-request 1000000 true] check-accounting");
            check("served-count = 1 and hub-cash-injected = 1000000 and [cash] of kiosk 0 = 0");
            routing();cmd("set cash-hub-mode \"Unlimited\" set cash-hub-selection \"Lowest degree\" initialize-interventions "
                + "ask kiosk 4 [set cash 0 setxy -9 -14] ask kiosk 0 [create-relationship-with kiosk 4]");ledger();
            check("[peer-trade-amount kiosk 4 true] of kiosk 0 > 0 and hub-cash-injected = 0");
            cmd("ask kiosk 0 [book-transfer kiosk 4 100 true] check-accounting");
            check("hub-cash-injected = 200 and [reserved-cash] of kiosk 4 = 100");

            fixture();cmd("set aggregator-coverage-count 5 set requests-per-tick 30 initialize-interventions repeat 50 [go] check-accounting");
            check("served-count = 1500 and closure-failed-count = 0 and cash-failed-count = 0 and efloat-failed-count = 0");
            check("initiated-count = 0 and external-started = 0 and aggregator-refills > 0");
            fixture();cmd("set aggregator-coverage-count 1 initialize-interventions");
            Object first=w.report("[who] of kiosks with [aggregator-served?]");
            cmd("set aggregator-coverage-count 3 initialize-interventions");
            check("count kiosks with [aggregator-served?] = 3");
            if(!((org.nlogo.core.LogoList)w.report("[who] of kiosks with [aggregator-served?]")).toJava().contains(((org.nlogo.core.LogoList)first).toJava().get(0))) throw new AssertionError("Aggregator coverage not nested");

            routing();cmd("set service-support-percent 100 initialize-interventions ask kiosk 0 [book-transfer kiosk 1 100 true serve-request 10 true] check-accounting");
            check("served-count = 1 and supported-trip-count = 1 and [away-until] of kiosk 0 = 12");
            routing();cmd("ask kiosk 0 [book-transfer kiosk 1 100 true serve-request 10 true] check-accounting");
            check("closure-failed-count = 1 and served-count = 0");

            routing();cmd("set external-mode \"Peers then external\" set external-travel-ticks 0 set external-service-delay 0 "
                + "set trading-rule \"Fastest full refill\" ask kiosk 0 [set external-access? true rebalance] check-accounting");
            check("external-settled = 1 and initiated-count = 0");
            routing();cmd("set external-mode \"Peers then external\" set external-travel-ticks 0 set external-service-delay 0 "
                + "ask kiosk 0 [set external-access? true rebalance] check-accounting");
            check("initiated-count = 1 and external-started = 0");
            routing();cmd("set trading-rule \"Fastest full refill\" ask kiosk 1 [set cash 150 setxy -13 -14] "
                + "ask kiosk 2 [set participating? true set cash 900 setxy -9 -14]");ledger();
            cmd("ask kiosk 0 [rebalance] check-accounting");
            check("[partner] of [pending-transfer] of kiosk 0 = kiosk 2");

            fixture();cmd("set float-credit-limit 500 ask kiosk 0 [set efloat 0]");ledger();
            cmd("ask kiosk 0 [maintain-interventions] check-accounting");
            check("credit-drawn = 500 and [credit-outstanding] of kiosk 0 = 500 and [efloat] of kiosk 0 = 500");
            cmd("ask kiosk 0 [serve-request 400 true maintain-interventions] check-accounting");
            check("credit-repaid = 500 and [credit-outstanding] of kiosk 0 = 0 and [efloat] of kiosk 0 = 400");
            fixture();cmd("set float-credit-limit 500 ask kiosk 0 [set efloat 0]");ledger();
            cmd("ask kiosk 0 [serve-request 600 false] check-accounting");
            check("efloat-failed-count = 1 and credit-drawn = 500 and [credit-outstanding] of kiosk 0 = 500");

            cmd("initialize-controls set number-of-kiosks 12 set network-density 0.4 set cash-hub-mode \"Unlimited\" "
                + "set aggregator-coverage-count 2 set service-support-percent 50 set float-credit-limit 500 "
                + "set trading-rule \"Fastest full refill\" setup repeat 200 [go] check-accounting");
            check("count kiosks with [aggregator-served?] = 2 and count kiosks with [service-supported?] = 6");
            System.out.println("PASS: unchanged v1 and disabled-control baseline; matched capital and fixed geography; unlimited backing; aggregator guarantee/nesting; shop-open delay; timed routing; capped revolving credit and combined accounting.");
        } finally {w.dispose();}
        System.exit(0);
    }
}
